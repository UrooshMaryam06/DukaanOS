from dotenv import load_dotenv
load_dotenv()
from app.database.database import SessionLocal
from app.database.models import Order, Inventory, Product, PurchaseOrder, PurchaseOrderItem, AgentAction

db = SessionLocal()
sam = db.query(Product).filter_by(sku="FRZ-SAM-24").first()
sam.inventory.quantity = 10

new_qty = {"Zubair Canteen": 5, "Fatima Bakery": 3, "Hira Cafe": 3}
for o in db.query(Order).all():
    o.status, o.flag_reason = "pending", None
    for it in o.items:
        if it.product_id == sam.id and o.customer_name in new_qty:
            it.quantity = new_qty[o.customer_name]
    o.total_amount = sum(i.quantity * i.product.price for i in o.items)

db.query(PurchaseOrderItem).delete()
db.query(PurchaseOrder).delete()
db.query(AgentAction).delete()
db.commit()
print("Scenario updated")
db.close()
