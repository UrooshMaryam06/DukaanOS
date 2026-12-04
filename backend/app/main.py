import os
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel
from app.database.database import SessionLocal, engine, Base, ensure_business_schema
from app.database.models import (Product, Order, Supplier, PurchaseOrder,
                                 PurchaseOrderItem, AgentAction)
from app.database.seed import seed
from app.agent.agent import run_agent, AgentUnavailable

app = FastAPI(title="DukaanOS - Pakistani Retail AI Operating System", version="2.0.0")

# CORS middleware for modern frontend development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).parent / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)
DASHBOARD_FILE = STATIC_DIR / "dukaanos.html"

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class RunRequest(BaseModel):
    goal: str = "Review today's operations, run credit triage, and handle any stock shortages."


@app.on_event("startup")
def startup_event():
    # Automatically ensure tables and initial demo data are present
    Base.metadata.create_all(engine)
    ensure_business_schema()
    db = SessionLocal()
    try:
        from app.database.models_v2 import Shop
        if db.query(Shop).count() == 0:
            seed(force_refresh=False)
    finally:
        db.close()


@app.get("/")
def root(request: Request):
    # Default to serving the rich single-page shop application for browsers
    accept = request.headers.get("accept", "")
    if "application/json" in accept and "text/html" not in accept:
        return {"app": "DukaanOS", "version": "2.0.0", "store": "Ahmed General Store (Kiryana & Wholesale)", "dashboard": "/app"}
    return FileResponse(DASHBOARD_FILE)


@app.get("/health")
def health():
    return {"status": "ok", "system": "DukaanOS Agentic Engine"}


@app.get("/inventory")
def inventory(db=Depends(get_db)):
    return [{"sku": p.sku, "name": p.name, "category": p.category,
             "stock": p.inventory.quantity if p.inventory else 0,
             "reorder_level": p.inventory.reorder_level if p.inventory else 10,
             "supplier": p.supplier.name if p.supplier else "N/A"}
            for p in db.query(Product).order_by(Product.id).all()]


@app.get("/orders")
def orders(db=Depends(get_db)):
    return [{"id": o.id, "customer": o.customer_name, "status": o.status,
             "total_amount": o.total_amount, "flag_reason": o.flag_reason,
             "source": getattr(o, "source", "direct") or "direct"}
            for o in db.query(Order).order_by(Order.id).all()]


@app.get("/purchase-orders")
def purchase_orders(db=Depends(get_db)):
    result = []
    for po in db.query(PurchaseOrder).order_by(PurchaseOrder.id.desc()).all():
        supplier = db.get(Supplier, po.supplier_id)
        result.append({"id": po.id, "supplier": supplier.name if supplier else "Supplier",
                       "status": po.status, "total_cost": po.total_cost})
    return result


@app.get("/agent/actions")
def agent_actions(db=Depends(get_db)):
    return [{"id": a.id, "tool": a.tool_name, "status": a.status,
             "description": a.description, "timestamp": a.timestamp.strftime("%H:%M:%S") if a.timestamp else ""}
            for a in db.query(AgentAction).order_by(AgentAction.id.desc()).limit(20).all()]


@app.post("/agent/run")
def agent_run(req: RunRequest | None = None):
    try:
        return run_agent((req or RunRequest()).goal)
    except AgentUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.post("/demo/reset")
def demo_reset():
    seed(force_refresh=True)
    return {"status": "reset", "message": "DukaanOS reset to clean Kiryana Plus initial state with full Pakistan demo data"}


@app.get("/dashboard", include_in_schema=False)
@app.get("/app", include_in_schema=False)
def dashboard():
    return FileResponse(DASHBOARD_FILE)


@app.post("/purchase-orders/{po_id}/approve")
def approve_po(po_id: int, db=Depends(get_db)):
    po = db.get(PurchaseOrder, po_id)
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    if po.status != "draft":
        raise HTTPException(status_code=400, detail=f"PO is already {po.status}")
    from app.database.models_v2 import CashPosition
    cp = db.query(CashPosition).first()
    cash_available = cp.cash_on_hand if cp else 0.0
    if cash_available < po.total_cost:
        raise HTTPException(status_code=409, detail=f"Insufficient cash: Rs. {cash_available:,.0f} available")
    if cp:
        cp.cash_on_hand -= po.total_cost
    for it in po.items:
        if it.product and it.product.inventory:
            it.product.inventory.quantity += it.quantity
    po.status = "received"
    db.add(AgentAction(tool_name="human_approval", status="success",
                       description=f"PO #{po.id} approved by shop owner (PKR {po.total_cost:,.0f} paid)"))
    db.commit()
    return {"id": po.id, "status": po.status}


from app.routes_v2 import router as v2_router
from app.routes.auth import router as auth_router

app.include_router(v2_router)
app.include_router(auth_router)
