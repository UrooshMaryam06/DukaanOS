from dotenv import load_dotenv
load_dotenv()
from app.database.database import SessionLocal
from app.database.models import Product, Order
from app.database.models_v2 import Customer, Policy, Decision, CashPosition
db = SessionLocal()
print("decisions:", db.query(Decision).count())
print("policies:", db.query(Policy).count())
print("cash:", db.query(CashPosition).first().cash_on_hand)
print("samosa stock:", db.query(Product).filter(Product.sku == "FRZ-SAM-24").first().inventory.quantity)
print("pending orders:", db.query(Order).filter(Order.status == "pending").count())
z = db.query(Customer).filter(Customer.name == "Zubair Canteen").first()
print("Zubair:", z.balance_owed, z.days_overdue, z.on_time_rate)
