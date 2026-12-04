from dotenv import load_dotenv
load_dotenv()
from app.database.database import SessionLocal
from app.agent.triage import triage, replay_diff

db = SessionLocal()

print("\n=== BASELINE (no policy) ===")
before = triage(db, policies=[], dry_run=True)
for d in before:
    print(f"#{d['order_id']} {d['customer']:<22} {d['action']:<8} {d['reason']}")

policy = {"type": "max_days_overdue", "value": 30,
          "text": "No new credit for customers more than 30 days overdue"}
print("\n=== WITH POLICY:", policy["text"], "===")
after = triage(db, policies=[policy], dry_run=True)
for d in after:
    print(f"#{d['order_id']} {d['customer']:<22} {d['action']:<8} {d['reason']}")

print("\n=== WHAT FLIPPED ===")
flips = replay_diff(before, after)
if not flips:
    print("Nothing changed.")
for f in flips:
    print(f"#{f['order_id']} {f['customer']}: {f['from']} -> {f['to']}  (risk avoided PKR {f['risk_avoided']:,.0f})")
db.close()
