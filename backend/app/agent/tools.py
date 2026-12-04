import math
from sqlalchemy import func
from app.database.models import (Product, Inventory, Order, OrderItem,
                                 PurchaseOrder, PurchaseOrderItem, AgentAction)


def log_action(db, tool, status, description):
    db.add(AgentAction(tool_name=tool, status=status, description=description))
    db.commit()


def _pending_demand(db, product_id):
    return (db.query(func.coalesce(func.sum(OrderItem.quantity), 0))
            .join(Order, OrderItem.order_id == Order.id)
            .filter(OrderItem.product_id == product_id, Order.status == "pending")
            .scalar())


def check_stock(db, sku):
    p = db.query(Product).filter_by(sku=sku).first()
    if not p:
        return {"error": f"Unknown SKU {sku}"}
    stock = p.inventory.quantity
    demand = _pending_demand(db, p.id)
    result = {"sku": sku, "name": p.name, "stock": stock, "pending_demand": int(demand),
              "shortage": max(0, int(demand) - stock), "reorder_level": p.inventory.reorder_level}
    log_action(db, "check_stock", "success", f"{p.name}: stock {stock}, demand {demand}")
    return result


def find_shortages(db):
    shortages = []
    for p in db.query(Product).all():
        demand = int(_pending_demand(db, p.id))
        stock = p.inventory.quantity
        if demand > stock:
            shortages.append({"sku": p.sku, "name": p.name, "stock": stock,
                              "pending_demand": demand, "shortage": demand - stock})
    log_action(db, "find_shortages", "warning" if shortages else "success",
               f"{len(shortages)} product(s) short")
    return shortages


def create_purchase_order(db, sku, shortage):
    p = db.query(Product).filter_by(sku=sku).first()
    if not p:
        return {"error": f"Unknown SKU {sku}"}
    existing = (db.query(PurchaseOrderItem)
                .join(PurchaseOrder, PurchaseOrderItem.purchase_order_id == PurchaseOrder.id)
                .filter(PurchaseOrder.status == "draft", PurchaseOrderItem.product_id == p.id)
                .first())
    if existing:
        po = db.get(PurchaseOrder, existing.purchase_order_id)
        log_action(db, "create_purchase_order", "skipped",
                   f"Draft PO #{po.id} for {p.name} already exists")
        return {"po_id": po.id, "supplier": p.supplier.name, "quantity": existing.quantity,
                "unit_cost": existing.unit_cost, "total_cost": po.total_cost,
                "note": "Draft PO already existed; no new PO created"}
    moq = p.supplier.minimum_order_quantity
    qty = max(moq, math.ceil(shortage / moq) * moq)
    total = qty * p.cost_price
    po = PurchaseOrder(supplier_id=p.supplier_id, status="draft", total_cost=total)
    db.add(po)
    db.flush()
    db.add(PurchaseOrderItem(purchase_order_id=po.id, product_id=p.id,
                             quantity=qty, unit_cost=p.cost_price))
    db.commit()
    log_action(db, "create_purchase_order", "success",
               f"Draft PO #{po.id}: {qty} x {p.name} from {p.supplier.name}, Rs. {total:,.0f}")
    return {"po_id": po.id, "supplier": p.supplier.name, "quantity": qty,
            "unit_cost": p.cost_price, "total_cost": total, "moq": moq}


def flag_unfulfillable_orders(db, sku):
    p = db.query(Product).filter_by(sku=sku).first()
    if not p:
        return {"error": f"Unknown SKU {sku}"}
    remaining = p.inventory.quantity
    flagged = []
    orders = (db.query(Order).join(OrderItem).filter(Order.status == "pending",
              OrderItem.product_id == p.id).order_by(Order.order_date, Order.id).all())
    for o in orders:
        qty = sum(i.quantity for i in o.items if i.product_id == p.id)
        if qty <= remaining:
            remaining -= qty
        else:
            o.status = "awaiting_restock"
            o.flag_reason = f"Insufficient stock of {p.name}"
            flagged.append({"order_id": o.id, "customer": o.customer_name, "quantity": qty})
    db.commit()
    log_action(db, "flag_unfulfillable_orders", "warning",
               f"Flagged {len(flagged)} order(s) for {p.name}")
    return {"flagged_orders": flagged}


def get_customer_khata(db, customer_name: str):
    from app.database.models_v2 import Customer
    c = db.query(Customer).filter(Customer.name.ilike(f"%{customer_name}%")).first()
    if not c:
        return {"error": f"Customer '{customer_name}' not found"}
    result = {
        "name": c.name,
        "phone": c.phone,
        "credit_limit": c.credit_limit,
        "balance_owed": c.balance_owed,
        "days_overdue": c.days_overdue,
        "on_time_rate": c.on_time_rate,
        "status": "critical_defaulter" if c.days_overdue > 30 else "healthy" if c.days_overdue == 0 else "watch"
    }
    log_action(db, "get_customer_khata", "success", f"Khata checked for {c.name}: Rs. {c.balance_owed:,.0f} owed, {c.days_overdue}d overdue")
    return result


def record_payment(db, customer_name: str, amount: float, note: str = "Cash settlement"):
    from app.database.models_v2 import Customer, LedgerEntry, CashPosition
    c = db.query(Customer).filter(Customer.name.ilike(f"%{customer_name}%")).first()
    if not c:
        return {"error": f"Customer '{customer_name}' not found"}
    if amount <= 0:
        raise ValueError("Payment amount must be greater than zero")
    if amount > c.balance_owed:
        raise ValueError(f"Payment exceeds the outstanding balance of Rs. {c.balance_owed:,.0f}")
    c.balance_owed -= amount
    if c.balance_owed == 0:
        c.days_overdue = 0
    db.add(LedgerEntry(customer=c.name, amount=-amount, note=note))
    cp = db.query(CashPosition).first()
    if cp is None:
        cp = CashPosition(cash_on_hand=0.0, shop_id=c.shop_id)
        db.add(cp)
    cp.cash_on_hand += amount
    db.commit()
    log_action(db, "record_payment", "success", f"Recorded payment of Rs. {amount:,.0f} for {c.name}. New balance: Rs. {c.balance_owed:,.0f}")
    return {"customer": c.name, "amount_paid": amount, "new_balance": c.balance_owed, "days_overdue": c.days_overdue}


def run_triage_and_allocation(db, dry_run: bool = False):
    from app.agent.triage import triage, active_policies
    policies = active_policies(db)
    decisions = triage(db, policies=policies, dry_run=dry_run)
    held = sum(1 for d in decisions if d["action"] == "hold")
    served = sum(1 for d in decisions if d["action"] == "serve")
    partial = sum(1 for d in decisions if d["action"] == "partial")
    total_risk = sum(d.get("risk_amount", 0) for d in decisions if d["action"] == "hold")
    log_action(db, "triage_orders", "success", f"Triaged {len(decisions)} orders: {served} served, {partial} partial, {held} held (Rs. {total_risk:,.0f} risk avoided)")
    return {"total": len(decisions), "served": served, "partial": partial, "held": held, "risk_avoided": total_risk, "decisions": decisions}


def send_customer_whatsapp(db, customer_name: str, message: str, message_type: str = "alert"):
    from app.database.models_v2 import WhatsAppMessage, Customer
    c = db.query(Customer).filter(Customer.name.ilike(f"%{customer_name}%")).first()
    phone = c.phone if c else "0300-1234567"
    actual_name = c.name if c else customer_name
    db.add(WhatsAppMessage(customer_name=actual_name, phone=phone, sender="dukaanos", message=message, message_type=message_type))
    db.commit()
    log_action(db, "send_customer_whatsapp", "success", f"Sent WhatsApp ({message_type}) to {actual_name}: {message[:60]}...")
    return {"customer": actual_name, "phone": phone, "status": "sent", "message": message}


def get_financial_summary(db):
    from app.database.models_v2 import CashPosition, Customer
    cp = db.query(CashPosition).first()
    cash = cp.cash_on_hand if cp else 0
    total_receivables = sum(c.balance_owed for c in db.query(Customer).all())
    at_risk_receivables = sum(c.balance_owed for c in db.query(Customer).filter(Customer.days_overdue > 15).all())
    draft_pos = sum(po.total_cost for po in db.query(PurchaseOrder).filter_by(status="draft").all())
    return {
        "cash_on_hand": cash,
        "total_receivables": total_receivables,
        "at_risk_receivables": at_risk_receivables,
        "pending_po_commitments": draft_pos,
        "net_working_capital": (cash + total_receivables) - draft_pos
    }

