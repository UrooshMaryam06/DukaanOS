from dotenv import load_dotenv
load_dotenv()
from app.database.database import SessionLocal
from app.database.models_v2 import Customer, CashPosition, LedgerEntry, Policy, Decision

db = SessionLocal()
db.query(Decision).delete(); db.query(Policy).delete()
db.query(LedgerEntry).delete(); db.query(Customer).delete(); db.query(CashPosition).delete()

rows = [
    # name, credit_limit, balance_owed, days_overdue, on_time_rate (demo data, not real people)
    ("Ali Traders",          80000, 12000,  0, 0.95),
    ("Zubair Canteen",       60000, 85000, 45, 0.40),
    ("Fatima Bakery",        40000,  4000,  0, 0.98),
    ("Hira Cafe",            30000, 12000,  5, 0.85),
    ("Bilal General Store", 100000, 30000, 10, 0.80),
    ("Noor Mart",            50000, 18000,  2, 0.90),
]
for n, lim, bal, late, rate in rows:
    db.add(Customer(name=n, credit_limit=lim, balance_owed=bal, days_overdue=late, on_time_rate=rate))
    db.add(LedgerEntry(customer=n, amount=bal, note="Demo data: outstanding balance"))
db.add(CashPosition(cash_on_hand=20000))
db.commit()
print("Seeded", len(rows), "customers and cash position PKR 20,000")
