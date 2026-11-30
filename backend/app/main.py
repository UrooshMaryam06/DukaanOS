from fastapi import FastAPI, Depends, HTTPException
from pydantic import BaseModel
from app.database.database import SessionLocal
from app.database.models import (Product, Order, Supplier, PurchaseOrder,
                                 PurchaseOrderItem, AgentAction)
from app.agent.agent import run_agent, AgentUnavailable

app = FastAPI(title="DukaanOS")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class RunRequest(BaseModel):
    goal: str = "Review today's operations and handle any stock problems."


@app.get("/")
def root():
    return {"app": "DukaanOS", "store": "Kiryana Plus"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/inventory")
def inventory(db=Depends(get_db)):
    return [{"sku": p.sku, "name": p.name, "category": p.category,
             "stock": p.inventory.quantity, "reorder_level": p.inventory.reorder_level,
             "supplier": p.supplier.name}
            for p in db.query(Product).order_by(Product.id).all()]


@app.get("/orders")
def orders(db=Depends(get_db)):
    return [{"id": o.id, "customer": o.customer_name, "status": o.status,
             "total_amount": o.total_amount, "flag_reason": o.flag_reason}
            for o in db.query(Order).order_by(Order.id).all()]


@app.get("/purchase-orders")
def purchase_orders(db=Depends(get_db)):
    result = []
    for po in db.query(PurchaseOrder).order_by(PurchaseOrder.id).all():
        supplier = db.get(Supplier, po.supplier_id)
        result.append({"id": po.id, "supplier": supplier.name,
                       "status": po.status, "total_cost": po.total_cost})
    return result


@app.get("/agent/actions")
def agent_actions(db=Depends(get_db)):
    return [{"id": a.id, "tool": a.tool_name, "status": a.status,
             "description": a.description}
            for a in db.query(AgentAction).order_by(AgentAction.id).all()]


@app.post("/agent/run")
def agent_run(req: RunRequest | None = None):
    try:
        return run_agent((req or RunRequest()).goal)
    except AgentUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.post("/demo/reset")
def demo_reset(db=Depends(get_db)):
    db.query(Order).update({"status": "pending", "flag_reason": None})
    db.query(PurchaseOrderItem).delete()
    db.query(PurchaseOrder).delete()
    db.query(AgentAction).delete()
    db.commit()
    return {"status": "reset", "message": "Samosa scenario restored"}


from pathlib import Path
from fastapi.responses import FileResponse

DASHBOARD = Path(__file__).parent / "static" / "dashboard.html"


@app.get("/dashboard", include_in_schema=False)
def dashboard():
    return FileResponse(DASHBOARD)


@app.post("/purchase-orders/{po_id}/approve")
def approve_po(po_id: int, db=Depends(get_db)):
    po = db.get(PurchaseOrder, po_id)
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    if po.status != "draft":
        raise HTTPException(status_code=400, detail=f"PO is already {po.status}")
    po.status = "approved"
    db.add(AgentAction(tool_name="human_approval", status="success",
                       description=f"PO #{po.id} approved by shop owner"))
    db.commit()
    return {"id": po.id, "status": po.status}
