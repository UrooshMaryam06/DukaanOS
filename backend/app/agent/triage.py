from app.database.models import Order, Inventory
from app.database.models_v2 import Customer, Policy, Decision


def active_policies(db):
    return [{"id": p.id,
             "type": p.rule_type,
             "value": p.rule_value,
             "target": getattr(p, "target", "all") or "all",
             "text": p.text_original}
            for p in db.query(Policy).filter_by(active=True).all()]


def _policy_hold(customer, policies):
    """Return the policy that blocks this customer, or None."""
    if not customer:
        return None
    for p in policies:
        ptype = p.get("type")
        val = p.get("value", 0)
        target = p.get("target", "all")

        # Target check
        if target and target != "all" and target.lower() not in customer.name.lower():
            continue

        if ptype == "max_days_overdue" and customer.days_overdue > val:
            return p
        if ptype == "max_balance" and customer.balance_owed > val:
            return p
        if ptype == "credit_limit_exceeded" and customer.balance_owed > customer.credit_limit:
            return p
        if ptype == "min_on_time_rate" and customer.on_time_rate < (val if val <= 1.0 else val / 100.0):
            return p
        if ptype == "customer_hold" and (target.lower() in customer.name.lower() or val == customer.id):
            return p
    return None


def triage(db, policies=None, dry_run=True):
    """Decide serve / partial / hold for pending orders.

    dry_run=True: compute only, write nothing (used for instant simulation & replay).
    dry_run=False: commit decisions to DB and update order statuses.
    """
    if policies is None:
        policies = active_policies(db)

    stock = {inv.product_id: inv.quantity for inv in db.query(Inventory).all()}
    customers = {c.name: c for c in db.query(Customer).all()}
    orders = db.query(Order).filter(Order.status.in_(["pending", "ready", "partially_ready", "on_hold"])).order_by(Order.order_date, Order.id).all()

    decisions = []
    total_risk_avoided = 0.0

    for o in orders:
        c = customers.get(o.customer_name)
        blocked = _policy_hold(c, policies)
        if blocked:
            # Value of goods this customer would have consumed at this point in the queue
            at_risk = sum(min(it.quantity, stock.get(it.product_id, 0)) * (it.product.price or 0)
                          for it in o.items)
            total_risk_avoided += at_risk
            decisions.append({
                "order_id": o.id,
                "customer": o.customer_name,
                "action": "hold",
                "reason": f"{o.customer_name} held by policy: {blocked['text']} (Overdue: {c.days_overdue} days, Balance: Rs. {c.balance_owed:,.0f})",
                "policy_cited": blocked["text"],
                "risk_amount": at_risk,
                "items": [{"sku": it.product.sku, "name": it.product.name, "requested": it.quantity, "allocated": 0} for it in o.items]
            })
            continue

        full, any_given, short_lines = True, False, []
        allocated_items = []
        for it in o.items:
            give = min(it.quantity, stock.get(it.product_id, 0))
            stock[it.product_id] = stock.get(it.product_id, 0) - give
            allocated_items.append({"sku": it.product.sku, "name": it.product.name, "requested": it.quantity, "allocated": give})
            if give < it.quantity:
                full = False
                short_lines.append(f"{it.product.name}: short by {it.quantity - give}")
            if give > 0:
                any_given = True

        if full:
            action, reason = "serve", "Stock available for all requested items."
        elif any_given:
            action, reason = "partial", "Partly served. " + "; ".join(short_lines)
        else:
            action, reason = "hold", "Out of stock after earlier orders. " + "; ".join(short_lines)

        decisions.append({
            "order_id": o.id,
            "customer": o.customer_name,
            "action": action,
            "reason": reason,
            "policy_cited": None,
            "risk_amount": 0,
            "items": allocated_items
        })

    if not dry_run:
        status_map = {"serve": "ready", "partial": "partially_ready", "hold": "on_hold"}
        for d in decisions:
            db.add(Decision(order_id=d["order_id"], customer=d["customer"], action=d["action"],
                            reason=d["reason"], policy_cited=d["policy_cited"],
                            risk_amount=d["risk_amount"], dry_run=False))
            order = db.get(Order, d["order_id"])
            if order:
                order.status = status_map[d["action"]]
                order.flag_reason = d["reason"]
        db.commit()

    return decisions


def replay_diff(before, after):
    """Computes which decisions changed between two runs and overall impact."""
    old = {d["order_id"]: d for d in before}
    flips = []
    total_risk_avoided = 0.0
    freed_orders_count = 0

    for d in after:
        o = old.get(d["order_id"])
        if o and o["action"] != d["action"]:
            risk = d.get("risk_amount", 0)
            if d["action"] == "hold":
                total_risk_avoided += risk
            elif d["action"] == "serve":
                freed_orders_count += 1

            flips.append({
                "order_id": d["order_id"],
                "customer": d["customer"],
                "from": o["action"],
                "to": d["action"],
                "risk_avoided": risk,
                "reason": d["reason"]
            })

    return {
        "flips": flips,
        "total_risk_avoided": total_risk_avoided,
        "freed_orders_count": freed_orders_count
    }

