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
               f"Draft PO #{po.id}: {qty} x {p.name} from {p.supplier.name}, PKR {total:,.0f}")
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
