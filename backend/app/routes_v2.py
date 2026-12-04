import os
import re
import base64
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func
from app.database.database import SessionLocal
from app.database.models import (Product, Inventory, Order, OrderItem,
                                 PurchaseOrder, PurchaseOrderItem, AgentAction, Supplier)
from app.database.models_v2 import Customer, Policy, CashPosition, WhatsAppMessage, LedgerEntry
from app.agent.triage import triage, replay_diff, active_policies
from app.agent.multimodal import parse_voice_transcript_or_text, parse_parchi_image
from app.agent import tools

router = APIRouter()
STATIC = Path(__file__).parent / "static"


class TextIn(BaseModel):
    text: str


class RuleIn(BaseModel):
    text: str
    type: str
    value: float
    target: str = "all"
    heard: str = ""


class VoiceNoteIn(BaseModel):
    text: str
    audio_base64: Optional[str] = None


class ParchiIn(BaseModel):
    image_base64: Optional[str] = None
    preset_id: Optional[str] = None
    mime_type: str = "image/jpeg"
    filename: Optional[str] = None


class PaymentIn(BaseModel):
    customer_name: str
    amount: float
    note: Optional[str] = "Cash payment"


class OrderItemIn(BaseModel):
    sku: str
    quantity: int


class OrderCreateIn(BaseModel):
    customer_name: str
    items: List[OrderItemIn]
    source: str = "direct"
    notes: Optional[str] = None
    image_base64: Optional[str] = None
    filename: Optional[str] = None


class WhatsAppSendIn(BaseModel):
    customer_name: str
    message: str
    sender: str = "customer" # "customer" or "dukaanos"
    message_type: str = "order"


def _payload(db):
    baseline = triage(db, policies=[], dry_run=True)
    policies = active_policies(db)
    current = triage(db, policies=policies, dry_run=True)
    diff = replay_diff(baseline, current)
    
    for f in diff["flips"]:
        if f["to"] == "serve" and not f["risk_avoided"]:
            f["label"] = "Now fully served"
        elif f["to"] == "hold":
            f["label"] = f"Risk avoided Rs. {f['risk_avoided']:,.0f}"
        else:
            f["label"] = f"Changed from {f['from']} to {f['to']}"

    return {
        "baseline": baseline,
        "current": current,
        "policies": policies,
        "flips": diff["flips"],
        "total_risk_avoided": diff["total_risk_avoided"],
        "freed_orders_count": diff["freed_orders_count"]
    }


def _create_order(db, customer_name, items, source="direct", notes=None, image_base64=None, filename=None):
    if not customer_name.strip() or not items:
        raise HTTPException(422, "A customer and at least one identified product are required")

    order = Order(
        customer_name=customer_name.strip(),
        status="pending",
        source=source,
        notes=notes,
        source_image=image_base64,
        source_filename=filename,
    )
    db.add(order)
    db.flush()
    total = 0.0
    for item in items:
        product = db.query(Product).filter_by(sku=item["sku"]).first()
        if not product:
            raise HTTPException(422, f"Unknown product SKU: {item['sku']}")
        quantity = int(item["quantity"])
        if quantity <= 0:
            raise HTTPException(422, "Product quantities must be positive")
        db.add(OrderItem(order_id=order.id, product_id=product.id, quantity=quantity))
        total += (product.price or 0) * quantity

    order.total_amount = total
    db.add(AgentAction(
        tool_name=f"{source}_order",
        status="success",
        description=f"{source.title()} order #{order.id} created for {order.customer_name}: Rs. {total:,.0f}",
    ))
    return order


@router.get("/triage")
def get_triage():
    db = SessionLocal()
    try:
        return _payload(db)
    finally:
        db.close()


@router.get("/api/state")
@router.get("/api/v2/state")
def get_state():
    db = SessionLocal()
    try:
        products = []
        now = datetime.now()
        week_ago = now - timedelta(days=7)
        velocity_by_product = {}
        for line in db.query(OrderItem).join(Order).filter(
            Order.status.in_(["approved", "partial"]),
            Order.order_date >= week_ago,
        ).all():
            fulfilled = line.fulfilled_quantity
            if fulfilled is None and line.order.status == "approved":
                fulfilled = line.quantity
            velocity_by_product[line.product_id] = velocity_by_product.get(line.product_id, 0) + (fulfilled or 0)

        pending_demand_by_product = dict(
            db.query(OrderItem.product_id, func.coalesce(func.sum(OrderItem.quantity), 0))
            .join(Order, OrderItem.order_id == Order.id)
            .filter(Order.status == "pending")
            .group_by(OrderItem.product_id)
            .all()
        )
        cp = db.query(CashPosition).first()
        cash = cp.cash_on_hand if cp else 0
        draft_pos = db.query(PurchaseOrder).filter_by(status="draft").all()
        reserved_cash = sum(po.total_cost for po in draft_pos)
        restock_cash = max(0, cash - reserved_cash)
        covered_product_ids = {
            row[0] for row in db.query(PurchaseOrderItem.product_id)
            .join(PurchaseOrder, PurchaseOrderItem.purchase_order_id == PurchaseOrder.id)
            .filter(PurchaseOrder.status == "draft")
            .all()
        }
        for p in db.query(Product).order_by(Product.id).all():
            stock = p.inventory.quantity if p.inventory else 0
            reorder = p.inventory.reorder_level if p.inventory else 10
            pending_demand = int(pending_demand_by_product.get(p.id, 0))
            daily_rate = velocity_by_product.get(p.id, 0) / 7
            target_stock = max(reorder, int(daily_rate * 7 + 0.999999) + pending_demand)
            desired_qty = max(0, target_stock - stock)
            supplier_moq = p.supplier.minimum_order_quantity if p.supplier else 1
            if desired_qty:
                desired_qty = max(supplier_moq, ((desired_qty + supplier_moq - 1) // supplier_moq) * supplier_moq)
            unit_cost = p.cost_price or 0
            already_ordered = p.id in covered_product_ids
            affordable_qty = int(restock_cash // unit_cost) if unit_cost > 0 else desired_qty
            suggested_qty = 0 if already_ordered or affordable_qty < supplier_moq else min(desired_qty, affordable_qty)
            estimated_cost = suggested_qty * unit_cost
            products.append({
                "id": p.id,
                "name": p.name,
                "sku": p.sku,
                "category": p.category,
                "price": p.price,
                "cost_price": p.cost_price,
                "stock": stock,
                "inventory_qty": stock,
                "reorder_level": reorder,
                "is_low": stock <= reorder,
                "supplier": p.supplier.name if p.supplier else "Direct",
                "pending_demand": pending_demand,
                "daily_sales_rate": round(daily_rate, 2),
                "suggested_restock_qty": suggested_qty,
                "suggested_restock_cost": estimated_cost,
                "restock_note": (
                    "Already covered by a draft purchase order" if already_ordered
                    else "Insufficient cash for supplier minimum" if desired_qty and suggested_qty == 0
                    else None
                ),
                "inventory_value": stock * (p.cost_price or 0),
            })

        customers = []
        total_owed = 0.0
        total_risk = 0.0
        for c in db.query(Customer).order_by(Customer.id).all():
            total_owed += c.balance_owed
            if c.days_overdue > 15:
                total_risk += c.balance_owed
            
            # Risk tier
            if c.days_overdue > 30 or c.balance_owed > c.credit_limit:
                risk_tier = "High Risk"
            elif c.days_overdue > 0:
                risk_tier = "Medium Risk"
            else:
                risk_tier = "Healthy"

            customers.append({
                "id": c.id,
                "name": c.name,
                "phone": c.phone,
                "owed": c.balance_owed,
                "limit": c.credit_limit,
                "overdue": c.days_overdue,
                "on_time_rate": c.on_time_rate,
                "risk_tier": risk_tier
            })

        orders = []
        for o in db.query(Order).order_by(Order.id).all():
            orders.append({
                "id": o.id,
                "customer": o.customer_name,
                "status": o.status,
                "total_amount": o.total_amount,
                "fulfilled_amount": o.fulfilled_amount,
                "source": getattr(o, "source", "direct") or "direct",
                "source_image": o.source_image,
                "source_filename": o.source_filename,
                "flag_reason": o.flag_reason,
                "order_date": o.order_date.isoformat() if o.order_date else None,
                "items": [{
                    "name": it.product.name,
                    "sku": it.product.sku,
                    "qty": it.quantity,
                    "fulfilled_qty": it.fulfilled_quantity if it.fulfilled_quantity is not None else (it.quantity if o.status == "approved" else 0),
                    "remaining_qty": max(0, it.quantity - (it.fulfilled_quantity if it.fulfilled_quantity is not None else (it.quantity if o.status == "approved" else 0))),
                } for it in o.items]
            })

        pos = []
        for po in db.query(PurchaseOrder).order_by(PurchaseOrder.id.desc()).all():
            supplier = db.get(Supplier, po.supplier_id)
            items_list = [{"name": it.product.name if getattr(it, "product", None) else f"Product #{it.product_id}", "qty": it.quantity, "cost": it.unit_cost} for it in po.items]
            pos.append({
                "id": po.id,
                "supplier": supplier.name if supplier else "Supplier",
                "status": po.status,
                "total_cost": po.total_cost,
                "items": items_list
            })

        actions = [
            {"id": a.id, "tool": a.tool_name, "status": a.status, "description": a.description,
             "time": a.timestamp.strftime("%H:%M:%S") if a.timestamp else ""}
            for a in db.query(AgentAction).order_by(AgentAction.id.desc()).limit(15).all()
        ]

        # Key stats
        triage_info = _payload(db)
        today = now.date()
        today_orders = [o for o in db.query(Order).all() if o.order_date and o.order_date.date() == today]
        today_sales = sum(
            (o.fulfilled_amount if o.fulfilled_amount is not None else o.total_amount)
            for o in today_orders if o.status in ("approved", "partial")
        )
        payments_today = -sum(
            entry.amount for entry in db.query(LedgerEntry).filter(LedgerEntry.created_at >= datetime.combine(today, datetime.min.time()), LedgerEntry.amount < 0).all()
        )
        inventory_value = sum(item["inventory_value"] for item in products)
        low_stock_count = sum(1 for item in products if item["is_low"])
        pending_orders = [o for o in orders if o["status"] == "pending"]
        
        return {
            "products": products,
            "cash": cash,
            "customers": customers,
            "orders": orders,
            "purchase_orders": pos,
            "recent_actions": actions,
            "metrics": {
                "today_sales": today_sales,
                "pending_orders": len(pending_orders),
                "pending_order_value": sum(o["total_amount"] for o in pending_orders),
                "outstanding_udhaar": total_owed,
                "payments_received_today": payments_today,
                "cash_available": cash,
                "inventory_value": inventory_value,
                "low_stock_items": low_stock_count,
                "purchase_order_value": sum(p["total_cost"] for p in pos if p["status"] == "draft"),
                "orders_requiring_attention": sum(1 for decision in triage_info["current"] if decision["action"] != "serve"),
            },
            "stats": {
                "total_orders": len(orders),
                "total_owed": total_owed,
                "at_risk_receivables": total_risk,
                "risk_avoided_by_policy": triage_info["total_risk_avoided"],
                "draft_po_count": len([p for p in pos if p["status"] == "draft"]),
                "pending_po_cost": sum(p["total_cost"] for p in pos if p["status"] == "draft"),
                "today_sales": today_sales,
                "payments_received_today": payments_today,
                "inventory_value": inventory_value,
                "low_stock_items": low_stock_count,
            }
        }
    finally:
        db.close()


@router.get("/policies")
def get_policies():
    db = SessionLocal()
    try:
        return [{"id": p.id, "text": p.text_original, "type": p.rule_type,
                 "value": p.rule_value, "target": getattr(p, "target", "all") or "all",
                 "active": p.active}
                for p in db.query(Policy).order_by(Policy.id).all()]
    finally:
        db.close()


@router.post("/policy/parse")
@router.post("/api/policy/parse")
def parse_policy(body: TextIn):
    db = SessionLocal()
    try:
        product_catalog = [{"sku": p.sku, "name": p.name} for p in db.query(Product).all()]
    finally:
        db.close()
    parsed = parse_voice_transcript_or_text(body.text, product_catalog=product_catalog)
    if parsed.get("intent") == "create_policy" and parsed.get("policy_rule"):
        rule = parsed["policy_rule"]
        return {
            "heard": body.text.strip(),
            "type": rule.get("rule_type", "max_days_overdue"),
            "value": rule.get("rule_value", 30),
            "target": rule.get("target", "all"),
            "text": rule.get("explanation", f"Policy: {body.text.strip()}")
        }
    
    # Fallback to standard days regex
    t = body.text.lower()
    m = re.search(r"(\d+)\s*(?:days?|din|dino)", t) or re.search(r"(\d+)", t)
    n = int(m.group(1)) if m else 30
    return {
        "heard": body.text.strip(),
        "type": "max_days_overdue",
        "value": n,
        "target": "all",
        "text": f"No new credit for customers more than {n} days overdue"
    }


@router.post("/policy/confirm")
@router.post("/api/policy/confirm")
def confirm_policy(rule: RuleIn):
    db = SessionLocal()
    try:
        # Deactivate existing rule of same type & target to avoid conflict
        for p in db.query(Policy).filter_by(rule_type=rule.type, active=True).all():
            p.active = False
        new_p = Policy(
            text_original=rule.text,
            rule_type=rule.type,
            rule_value=rule.value,
            target=rule.target or "all",
            active=True
        )
        db.add(new_p)
        tools.log_action(db, "add_policy", "success", f"Activated policy: {rule.text}")
        db.commit()
        return _payload(db)
    finally:
        db.close()


@router.post("/policy/{pid}/toggle")
def toggle_policy(pid: int):
    db = SessionLocal()
    try:
        p = db.get(Policy, pid)
        if not p:
            raise HTTPException(404, "Policy not found")
        p.active = not p.active
        tools.log_action(db, "toggle_policy", "success", f"Policy #{p.id} set to active={p.active}")
        db.commit()
        return {"id": p.id, "active": p.active}
    finally:
        db.close()


@router.delete("/policy/{pid}")
@router.delete("/api/policy/{pid}")
def delete_policy(pid: int):
    db = SessionLocal()
    try:
        p = db.get(Policy, pid)
        if not p:
            raise HTTPException(404, "Policy not found")
        db.delete(p)
        tools.log_action(db, "delete_policy", "warning", f"Policy #{pid} deleted")
        db.commit()
        return {"deleted": pid}
    finally:
        db.close()


# ==========================================
# MULTIMODAL INGESTION (Voice, Parchi, Bills)
# ==========================================

@router.post("/api/multimodal/voice-note")
def process_voice_note(body: VoiceNoteIn):
    """Processes spoken Roman Urdu / Urdu notes into orders, rules, or payments."""
    db = SessionLocal()
    try:
        parsed = parse_voice_transcript_or_text(body.text)
        intent = parsed.get("intent")
        action_result = None

        if intent == "create_policy" and parsed.get("policy_rule"):
            rule = parsed["policy_rule"]
            p = Policy(
                text_original=rule.get("explanation", body.text),
                rule_type=rule.get("rule_type", "max_days_overdue"),
                rule_value=rule.get("rule_value", 30),
                target=rule.get("target", "all"),
                active=True
            )
            db.add(p)
            db.commit()
            action_result = {"type": "policy_created", "policy_id": p.id, "text": p.text_original}

        elif intent == "record_payment" and parsed.get("payment"):
            pmt = parsed["payment"]
            cname = parsed.get("customer_name")
            if not cname:
                raise HTTPException(422, "A customer could not be identified for this payment")
            try:
                res = tools.record_payment(db, cname, pmt.get("amount", 0), pmt.get("note", body.text))
            except ValueError as exc:
                raise HTTPException(422, str(exc))
            if "error" in res:
                raise HTTPException(404, res["error"])
            action_result = {"type": "payment_recorded", "data": res}

        elif intent == "create_order" and parsed.get("order_items"):
            cname = parsed.get("customer_name")
            if not cname:
                return {
                    "transcript": body.text,
                    "parsed": parsed,
                    "action_result": None,
                    "message": "Please verify the customer before creating this order.",
                    "triage_update": _payload(db),
                }
            valid_items = [
                {"sku": item["sku"], "quantity": item["quantity"]}
                for item in parsed["order_items"]
                if db.query(Product).filter_by(sku=item.get("sku")).first()
            ]
            if not valid_items:
                return {"transcript": body.text, "parsed": parsed, "action_result": None, "triage_update": _payload(db)}
            o = _create_order(db, cname, valid_items, "voice_note", body.text)
            db.commit()
            action_result = {"type": "order_created", "order_id": o.id, "total": o.total_amount}

        return {
            "transcript": body.text,
            "parsed": parsed,
            "action_result": action_result,
            "triage_update": _payload(db)
        }
    finally:
        db.close()


@router.post("/api/multimodal/parchi-ocr")
def process_parchi_slip(body: ParchiIn):
    """Processes handwritten parchi / bill images using Gemini Vision."""
    db = SessionLocal()
    try:
        if not body.image_base64:
            raise HTTPException(400, "Upload an image before analyzing the parchi")
        raw_image = body.image_base64.split(",", 1)[-1]
        try:
            image_bytes = base64.b64decode(raw_image, validate=True)
        except ValueError:
            raise HTTPException(400, "The uploaded image data is invalid")
        if not image_bytes or len(image_bytes) > 10 * 1024 * 1024:
            raise HTTPException(413, "Parchi images must be smaller than 10 MB")
        if not body.mime_type.startswith("image/"):
            raise HTTPException(415, "Only image uploads are supported")

        catalog = [{"sku": p.sku, "name": p.name} for p in db.query(Product).all()]
        parsed = parse_parchi_image(body.image_base64, body.mime_type, catalog)
        known_skus = {product["sku"] for product in catalog}
        for item in parsed.get("items", []):
            if item.get("sku") not in known_skus:
                item["sku"] = None
            try:
                item["quantity"] = int(item.get("quantity", 0))
            except (TypeError, ValueError):
                item["quantity"] = 0
        parsed["filename"] = body.filename or "parchi image"
        db.add(AgentAction(
            tool_name="parchi_ocr",
            status="success" if parsed.get("items") else "warning",
            description=f"Parchi image analyzed ({parsed.get('filename')}); {len(parsed.get('items', []))} item(s) detected.",
        ))
        db.commit()
        return {"parsed": parsed}
    finally:
        db.close()


@router.post("/api/orders")
def create_order(body: OrderCreateIn):
    db = SessionLocal()
    try:
        order = _create_order(
            db, body.customer_name,
            [item.model_dump() for item in body.items],
            body.source, body.notes, body.image_base64, body.filename,
        )
        db.commit()
        return {"id": order.id, "status": order.status, "total_amount": order.total_amount}
    finally:
        db.close()


@router.get("/api/multimodal/sample-parchi")
def sample_parchi():
    sample = Path(__file__).parent.parent / "test_inputs" / "list.jpeg"
    if not sample.is_file():
        raise HTTPException(404, "Sample parchi image is unavailable")
    return FileResponse(sample, media_type="image/jpeg", filename="handwritten-parchi.jpg")


@router.get("/api/multimodal/presets")
def get_multimodal_presets():
    """Preset scenarios for one-click hackathon demonstration."""
    return [
        {
            "id": "voice_policy_zubair",
            "type": "voice",
            "label": "Voice Rule: Halt credit for Zubair (Roman Urdu)",
            "text": "Zubair Canteen ka udhaar 30 din se zyada ho chuka hai, jab tak pichla clear na kare aik rupay ka maal nahi dena.",
            "intent": "create_policy"
        },
        {
            "id": "voice_order_fatima",
            "type": "voice",
            "label": "Voice Order: Fatima Bakery (Roman Urdu)",
            "text": "Bhai jaan Fatima Bakery se 3 samosa pack aur 2 biscuit packet bhej dein kal subah tak.",
            "intent": "create_order"
        },
        {
            "id": "voice_payment_ali",
            "type": "voice",
            "label": "Voice Payment: Ali Traders settled Rs. 10,000",
            "text": "Ali Traders ne abhi 10,000 rupay cash jama karwaye hain khata update kar dein.",
            "intent": "record_payment"
        },
        {
            "id": "parchi_fatima",
            "type": "parchi",
            "label": "Handwritten Parchi: Fatima Bakery (Slip #402)",
            "preview_text": "فاطمہ بیکری - 3 سموسہ پیک - 2 بسکٹ پیکٹ",
            "customer": "Fatima Bakery",
            "items": [
                {"name": "Frozen Samosa Pack (24 pcs)", "qty": 3},
                {"name": "Cream Biscuits", "qty": 2}
            ]
        }
    ]


# ==========================================
# WHATSAPP / SMS SIMULATOR
# ==========================================

@router.get("/api/whatsapp/messages")
def get_whatsapp_messages(customer: Optional[str] = None):
    db = SessionLocal()
    try:
        q = db.query(WhatsAppMessage)
        if customer:
            q = q.filter(WhatsAppMessage.customer_name.ilike(f"%{customer}%"))
        msgs = q.order_by(WhatsAppMessage.id.asc()).all()
        return [
            {
                "id": m.id,
                "customer": m.customer_name,
                "phone": m.phone,
                "sender": m.sender,
                "message": m.message,
                "type": m.message_type,
                "time": m.created_at.strftime("%H:%M") if m.created_at else "Now"
            }
            for m in msgs
        ]
    finally:
        db.close()


@router.post("/api/whatsapp/send")
def send_whatsapp_message(body: WhatsAppSendIn):
    db = SessionLocal()
    try:
        res = tools.send_customer_whatsapp(db, body.customer_name, body.message, body.message_type)
        return res
    finally:
        db.close()


@router.post("/api/whatsapp/simulate-incoming")
def simulate_whatsapp_incoming(body: WhatsAppSendIn):
    """Simulates an incoming WhatsApp order or inquiry from a Pakistani customer."""
    db = SessionLocal()
    try:
        # 1. Log customer message
        db.add(WhatsAppMessage(
            customer_name=body.customer_name,
            sender="customer",
            message=body.message,
            message_type="order"
        ))
        db.commit()

        # 2. Agent parses intent
        parsed = parse_voice_transcript_or_text(
            body.message,
            product_catalog=[{"sku": p.sku, "name": p.name} for p in db.query(Product).all()],
        )
        customer = db.query(Customer).filter(Customer.name.ilike(f"%{body.customer_name}%")).first()
        
        reply_message = ""
        valid_items = [
            {"sku": item.get("sku"), "quantity": item.get("quantity")}
            for item in parsed.get("order_items", [])
            if db.query(Product).filter_by(sku=item.get("sku")).first()
        ]
        blocked = bool(customer and (
            customer.days_overdue > 30 or customer.balance_owed > customer.credit_limit
        ))
        created_order = None
        if parsed.get("intent") == "create_order" and valid_items:
            created_order = _create_order(
                db, customer.name if customer else body.customer_name,
                valid_items, "whatsapp", body.message,
            )
            if blocked:
                created_order.status = "held"
                created_order.flag_reason = "Held by customer credit policy"
                db.add(AgentAction(
                    tool_name="hold_order",
                    status="warning",
                    description=f"WhatsApp order #{created_order.id} held by customer credit policy.",
                ))
        # 3. Check credit status and policies
        if blocked:
            reply_message = f"Mohtaram {customer.name}! Aapka pichla balance Rs. {customer.balance_owed:,.0f} ({customer.days_overdue} din se overdue) hai. DukaanOS ki policy ke tehat naya order hold par hai. Baraye mehrbani pichli payment clear karein taake order dispatch kiya ja sake."
            reply_type = "alert"
        else:
            items_str = ", ".join(f"{it['quantity']}x {it['sku']}" for it in valid_items) or "items"
            if created_order:
                reply_message = f"Salam {body.customer_name}! Aapka order #{created_order.id} ({items_str}) review queue mein add kar diya hai."
            elif parsed.get("intent") == "create_order":
                reply_message = "Order details could not be identified confidently; please review the original message before creating an order."
            else:
                reply_message = f"Salam {body.customer_name}! {parsed.get('summary', 'Message received.')}"
            reply_type = "dispatch"

        # Log DukaanOS auto-reply
        db.add(WhatsAppMessage(
            customer_name=body.customer_name,
            phone=customer.phone if customer else "0300-1234567",
            sender="dukaanos",
            message=reply_message,
            message_type=reply_type
        ))
        db.commit()

        return {
            "customer_message": body.message,
            "agent_reply": reply_message,
            "customer_status": {
                "balance": customer.balance_owed if customer else 0,
                "overdue": customer.days_overdue if customer else 0
            },
            "order_id": created_order.id if created_order else None,
        }
    finally:
        db.close()


# ==========================================
# KHATA & PAYMENTS
# ==========================================

@router.post("/api/khata/payment")
@router.post("/api/customers/payment")
def record_khata_payment(body: PaymentIn):
    db = SessionLocal()
    try:
        try:
            result = tools.record_payment(db, body.customer_name, body.amount, body.note or "Cash settlement")
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        if "error" in result:
            raise HTTPException(404, result["error"])
        return result
    finally:
        db.close()


# ==========================================
# ORDER APPROVALS & HUMAN-IN-THE-LOOP TRIAGE
# ==========================================

def _apply_order_approval(db, order: Order):
    """Internal helper to deduct stock, update customer Khata, record ledger debit, and trigger restock intelligence."""
    low_stock_prods = []
    fulfilled_this_time = 0.0
    all_fulfilled = True
    for it in order.items:
        prod = it.product
        if prod and prod.inventory:
            already_fulfilled = it.fulfilled_quantity or 0
            remaining = max(0, it.quantity - already_fulfilled)
            allocated = min(remaining, max(0, prod.inventory.quantity))
            if allocated < remaining:
                all_fulfilled = False
            if allocated:
                prod.inventory.quantity -= allocated
                it.fulfilled_quantity = already_fulfilled + allocated
                fulfilled_this_time += (prod.price or 0) * allocated
            if prod.inventory.quantity <= prod.inventory.reorder_level:
                low_stock_prods.append(prod)
        else:
            all_fulfilled = False

    if fulfilled_this_time <= 0:
        raise HTTPException(409, "No remaining items can be fulfilled from current stock")

    order.fulfilled_amount = (order.fulfilled_amount or 0) + fulfilled_this_time
    # Update Customer Khata balance
    customer = db.query(Customer).filter_by(name=order.customer_name).first()
    if not customer:
        customer = db.query(Customer).filter(Customer.name.ilike(f"%{order.customer_name}%")).first()
    if customer:
        customer.balance_owed += fulfilled_this_time
        db.add(LedgerEntry(
            customer=customer.name,
            amount=fulfilled_this_time,
            note=f"Order #{order.id} fulfilled ({fulfilled_this_time:,.0f} PKR)",
            shop_id=getattr(order, "shop_id", None) or getattr(customer, "shop_id", None)
        ))

    # Restock Intelligence: auto-draft PO for items reaching low stock
    for prod in low_stock_prods:
        if prod.supplier_id:
            existing_po = db.query(PurchaseOrder).filter_by(supplier_id=prod.supplier_id, status="draft").first()
            moq = prod.supplier.minimum_order_quantity if prod.supplier else 10
            reorder_qty = max(moq, (prod.inventory.reorder_level or 10) * 2)
            cost = reorder_qty * (prod.cost_price or 0)
            if not existing_po:
                new_po = PurchaseOrder(
                    supplier_id=prod.supplier_id,
                    status="draft",
                    total_cost=cost,
                    shop_id=getattr(order, "shop_id", None)
                )
                db.add(new_po)
                db.flush()
                db.add(PurchaseOrderItem(purchase_order_id=new_po.id, product_id=prod.id, quantity=reorder_qty, unit_cost=prod.cost_price))
                db.add(AgentAction(
                    tool_name="restock_intelligence",
                    status="warning",
                    description=f"Critical low stock on {prod.name} ({prod.inventory.quantity} left). Draft PO #{new_po.id} generated for {prod.supplier.name} (Rs. {cost:,.0f}).",
                ))
            else:
                item_exists = db.query(PurchaseOrderItem).filter_by(purchase_order_id=existing_po.id, product_id=prod.id).first()
                if not item_exists:
                    db.add(PurchaseOrderItem(purchase_order_id=existing_po.id, product_id=prod.id, quantity=reorder_qty, unit_cost=prod.cost_price))
                    existing_po.total_cost += cost

    order.status = "approved" if all_fulfilled else "partial"
    order.flag_reason = None if all_fulfilled else "Partially fulfilled; remaining quantities are shown below."


@router.post("/api/orders/{order_id}/approve")
def approve_individual_order(order_id: int):
    """Approve an individual customer order, deduct inventory, update customer Khata, and confirm dispatch."""
    db = SessionLocal()
    try:
        order = db.get(Order, order_id)
        if not order:
            raise HTTPException(404, "Order not found")
        if order.status == "approved":
            return {"id": order.id, "status": "approved", "message": "Already approved"}

        _apply_order_approval(db, order)
        db.add(AgentAction(
            tool_name="approve_order",
            status="success",
            description=f"Order #{order.id} for {order.customer_name} fulfilled for Rs. {order.fulfilled_amount:,.0f} (status: {order.status}).",
        ))
        db.commit()
        return {
            "id": order.id, "status": order.status, "customer": order.customer_name,
            "total": order.total_amount, "fulfilled_amount": order.fulfilled_amount,
        }
    finally:
        db.close()


class RejectOrderIn(BaseModel):
    reason: Optional[str] = "Held by merchant review"


@router.post("/api/orders/{order_id}/hold")
@router.post("/api/orders/{order_id}/reject")
def reject_individual_order(order_id: int, payload: Optional[RejectOrderIn] = None):
    """Reject or hold an individual customer order."""
    reason = payload.reason if payload else "Held by merchant review"
    db = SessionLocal()
    try:
        order = db.get(Order, order_id)
        if not order:
            raise HTTPException(404, "Order not found")
        
        order.status = "held"
        order.flag_reason = reason
        db.add(AgentAction(
            tool_name="hold_order",
            status="warning",
            description=f"Order #{order.id} for {order.customer_name} held: {reason}",
        ))
        db.commit()
        return {"id": order.id, "status": "held", "customer": order.customer_name, "reason": reason}
    finally:
        db.close()


@router.post("/api/orders/approve-all")
@router.post("/api/orders/batch-approve-safe")
def approve_all_recommended_orders():
    """Batch approve all orders recommended to serve by the triage engine."""
    db = SessionLocal()
    try:
        # Run triage to get current safe recommendations
        policies = active_policies(db)
        allocations = triage(db, policies=policies, dry_run=True)
        
        approved_count = 0
        total_pkr = 0.0

        for alloc in allocations:
            if alloc["action"] in ("serve", "partial"):
                oid = alloc["order_id"]
                order = db.get(Order, oid)
                if order and order.status == "pending":
                    _apply_order_approval(db, order)
                    approved_count += 1
                    total_pkr += order.total_amount

        db.add(AgentAction(
            tool_name="approve_all_orders",
            status="success",
            description=f"Batch approved {approved_count} safe orders (Total: Rs. {total_pkr:,.0f})",
        ))
        db.commit()
        return {"approved_count": approved_count, "total_pkr": total_pkr}
    finally:
        db.close()


# ==========================================
# PURCHASING
# ==========================================

@router.post("/api/purchase-orders/{po_id}/approve")
def approve_purchase_order(po_id: int):
    db = SessionLocal()
    try:
        po = db.get(PurchaseOrder, po_id)
        if not po:
            raise HTTPException(404, "Purchase Order not found")
        if po.status in ("approved", "received"):
            return {"id": po.id, "status": "approved", "note": "Already approved"}
        if po.status != "draft":
            raise HTTPException(409, f"Purchase order cannot be approved while {po.status}")
        
        cp = db.query(CashPosition).first()
        available_cash = cp.cash_on_hand if cp else 0.0
        if available_cash < po.total_cost:
            raise HTTPException(409, f"Insufficient cash: Rs. {available_cash:,.0f} available, Rs. {po.total_cost:,.0f} required")
        if cp:
            cp.cash_on_hand -= po.total_cost

        # Replenish stock in inventory
        for it in po.items:
            prod = it.product
            if prod and prod.inventory:
                prod.inventory.quantity += it.quantity

        po.status = "received"
        tools.log_action(db, "approve_po", "success", f"PO #{po.id} approved. Rs. {po.total_cost:,.0f} deducted from available cash.")
        db.commit()
        return {"success": True, "po_id": po.id, "id": po.id, "status": "received", "cash_remaining": cp.cash_on_hand if cp else 0}
    finally:
        db.close()


@router.post("/api/purchase-orders/{po_id}/reject")
def reject_purchase_order(po_id: int):
    """Reject or cancel a draft purchase order."""
    db = SessionLocal()
    try:
        po = db.get(PurchaseOrder, po_id)
        if not po:
            raise HTTPException(404, "Purchase Order not found")
        
        po.status = "cancelled"
        tools.log_action(db, "reject_po", "warning", f"PO #{po.id} cancelled by merchant.")
        db.commit()
        return {"id": po.id, "status": "cancelled"}
    finally:
        db.close()


@router.post("/api/purchase-orders/approve-all")
@router.post("/api/purchase-orders/batch-approve-safe")
def approve_all_purchase_orders():
    """Batch approve all draft purchase orders if cash is sufficient."""
    db = SessionLocal()
    try:
        drafts = db.query(PurchaseOrder).filter_by(status="draft").all()
        cp = db.query(CashPosition).first()
        current_cash = cp.cash_on_hand if cp else 0.0

        approved_count = 0
        total_cost = 0.0

        for po in drafts:
            if current_cash >= po.total_cost:
                current_cash -= po.total_cost
                for it in po.items:
                    prod = it.product
                    if prod and prod.inventory:
                        prod.inventory.quantity += it.quantity
                po.status = "received"
                approved_count += 1
                total_cost += po.total_cost

        if cp:
            cp.cash_on_hand = current_cash
            
        db.add(AgentAction(
            tool_name="approve_all_pos",
            status="success",
            description=f"Batch approved {approved_count} POs (Total cost: Rs. {total_cost:,.0f}). Cash remaining: Rs. {current_cash:,.0f}",
        ))
        db.commit()
        return {"approved_count": approved_count, "total_cost": total_cost, "cash_remaining": current_cash}
    finally:
        db.close()


# ==========================================
# COPILOT AI ASSISTANT (Live DB Tools + Natural Language)
# ==========================================

class CopilotIn(BaseModel):
    message: str


@router.post("/api/copilot/chat")
def copilot_chat(body: CopilotIn):
    """
    Kiryana Copilot agent:
    Inspects live shop database to answer questions about sales, khata debt, low stock,
    and cash safety in Roman Urdu, Urdu, or English.
    """
    msg = (body.message or "").strip().lower()
    db = SessionLocal()
    try:
        # 1. Fetch live shop context
        cp = db.query(CashPosition).first()
        cash = cp.cash_on_hand if cp else 0.0

        all_customers = db.query(Customer).all()
        debtors = [c for c in all_customers if c.balance_owed > 0]
        high_risk_debtors = [c for c in all_customers if c.days_overdue > 30 or c.balance_owed > c.credit_limit]

        today = datetime.now().date()
        all_orders = db.query(Order).all()
        today_orders = [o for o in all_orders if o.order_date and o.order_date.date() == today]
        approved_orders = [o for o in today_orders if o.status in ("approved", "partial")]
        pending_orders = [o for o in all_orders if o.status == "pending"]
        today_sales = sum(
            o.fulfilled_amount if o.fulfilled_amount is not None else o.total_amount
            for o in approved_orders
        )

        low_stock_items = []
        for p in db.query(Product).all():
            if p.inventory and p.inventory.quantity <= p.inventory.reorder_level:
                low_stock_items.append({
                    "name": p.name,
                    "stock": p.inventory.quantity,
                    "reorder": p.inventory.reorder_level,
                    "supplier": p.supplier.name if p.supplier else "Supplier"
                })

        draft_pos = db.query(PurchaseOrder).filter_by(status="draft").all()
        draft_po_total = sum(p.total_cost for p in draft_pos)
        customer_match = next((c for c in all_customers if c.name.lower() in msg), None)

        # 2. Check for Gemini API integration
        gemini_key = os.getenv("GEMINI_API_KEY")
        if gemini_key:
            try:
                from google import genai
                client = genai.Client(api_key=gemini_key)
                debtors_str = ", ".join(f"{c.name} (Rs. {c.balance_owed:,.0f}, {c.days_overdue}d late)" for c in high_risk_debtors) or "None"
                low_stock_str = ", ".join(f"{it['name']} ({it['stock']} left, min {it['reorder']})" for it in low_stock_items) or "None"
                system_instruction = (
                    "You are DukaanOS Kiryana Copilot, an AI operating system assistant for Ahmed Khan, "
                    "owner of 'Ahmed General Store' in F-10 Markaz, Islamabad.\n"
                    "Your job is to advise Ahmed on sales, customer udhaar (Khata debt), inventory shortages, "
                    "and supplier purchases.\n"
                    "Speak in natural, polite Roman Urdu mixed with business English (or Urdu if addressed in Urdu).\n"
                    f"Live Store Data:\n"
                    f"- Cash Available: Rs. {cash:,.0f}\n"
                    f"- Today's Sales (Approved): Rs. {today_sales:,.0f} ({len(approved_orders)} orders)\n"
                    f"- Pending Orders: {len(pending_orders)} orders awaiting triage\n"
                    f"- Overdue Debtors: {debtors_str}\n"
                    f"- Critical Low Stock: {low_stock_str}\n"
                    f"- Draft POs Pending: Rs. {draft_po_total:,.0f}\n"
                    "Be direct, concise, and provide clear recommendations (e.g. Hold Zubair, Restock Oil, Safe to approve)."
                )
                response = client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=body.message,
                    config={"system_instruction": system_instruction}
                )
                if response.text:
                    return {
                        "reply": response.text.strip(),
                        "mode": "gemini_agent",
                        "context": {
                            "cash": cash,
                            "sales": today_sales,
                            "pending_orders": len(pending_orders),
                            "low_stock_count": len(low_stock_items)
                        }
                    }
            except Exception as e:
                pass  # Fall through to deterministic intelligence

        # 3. Deterministic Local Intelligence Engine (Fast, zero-latency, 100% reliable)
        reply = ""
        # Stock / Shortages query (check first to avoid 'khatam' substring false-positives)
        if any(w in msg for w in ["stock", "khatam", "short", "oil", "samosa", "maal", "inventory", "mangwana", "reorder"]):
            if low_stock_items:
                items_bullet = "\n".join([f"• **{it['name']}**: sirf {it['stock']} bache hain (Min: {it['reorder']}) -> Supplier: {it['supplier']}" for it in low_stock_items])
                recommendation = (
                    "Draft purchase orders exist; check cash availability before approving."
                    if draft_po_total > 0 and cash < draft_po_total
                    else "Review live stock and supplier proposals before ordering."
                )
                reply = (
                    f"🚨 **Low Stock Warning:**\n{items_bullet}\n\n"
                    f"💡 **Restock:** {recommendation}"
                )
            else:
                reply = "✅ Tamam items ka stock filhal normal aur healthy level par hai."
        # Sales query
        elif any(w in msg for w in ["pending", "orders", "order count", "awaiting"]):
            reply = (
                f"**Pending Orders:** {len(pending_orders)} orders awaiting review, "
                f"worth Rs. {sum(o.total_amount for o in pending_orders):,.0f}."
            )
        elif any(w in msg for w in ["sale", "sales", "aaj", "today", "kamai", "revenue", "biki", "sold", "sell"]):
            reply = (
                f"📊 **Aaj ki Total Sales:** Rs. {today_sales:,.0f} ({len(approved_orders)} orders approved).\n"
                f"Abhi **{len(pending_orders)} orders pending** hain jinki kul qeemat Rs. {sum(o.total_amount for o in pending_orders):,.0f} hai."
            )
        # Customer / Zubair / Udhaar query
        elif customer_match or any(w in msg for w in ["udhaar", " khata", "khata ", "debt", "risk"]):
            if customer_match:
                status = "High Risk" if customer_match.days_overdue > 30 or customer_match.balance_owed > customer_match.credit_limit else "Within limit"
                reply = (
                    f"**{customer_match.name} Khata:** Rs. {customer_match.balance_owed:,.0f} outstanding "
                    f"(credit limit Rs. {customer_match.credit_limit:,.0f}, {customer_match.days_overdue} days overdue; {status})."
                )
            else:
                total_owed = sum(c.balance_owed for c in all_customers)
                highest = max(all_customers, key=lambda customer: customer.balance_owed, default=None)
                highest_text = f"{highest.name}: Rs. {highest.balance_owed:,.0f}" if highest else "None"
                reply = (
                    f"📒 **Dukaan Khata Summary:**\n"
                    f"- Total Udhaar (Outstanding Credit): Rs. {total_owed:,.0f}\n"
                    f"- High Risk Accounts: {len(high_risk_debtors)} (largest outstanding: {highest_text})."
                )
        # Cash / Liquidity query
        elif any(w in msg for w in ["cash", "paisa", "paise", "tijori", "liquidity"]):
            reply = (
                f"💰 **Cash Available:** Rs. {cash:,.0f}\n"
                f"- Draft Supplier POs: Rs. {draft_po_total:,.0f}\n"
                f"- Net Safe Cash: Rs. {max(0, cash - draft_po_total):,.0f}\n"
                + ("Current cash covers the draft PO commitments." if cash >= draft_po_total else "Current cash does not cover all draft PO commitments.")
            )
        # General help or greeting
        else:
            reply = (
                f"Salam Ahmed bhai! DukaanOS Copilot active hai.\n"
                f"Aap mujhse pooch sakte hain:\n"
                f"1. *'Aaj kitni sale hui?'*\n"
                f"2. *'Zubair ka order approve karun ya hold?'*\n"
                f"3. *'Konsa stock khatam hone wala hai?'*\n"
                f"4. *'Dukaan ki cash position kaisi hai?'*"
            )

        return {
            "reply": reply,
            "mode": "local_agent",
            "context": {
                "cash": cash,
                "sales": today_sales,
                "pending_orders": len(pending_orders),
                "low_stock_count": len(low_stock_items)
            }
        }
    finally:
        db.close()


@router.get("/app")
def app_page():
    return FileResponse(STATIC / "dukaanos.html")
