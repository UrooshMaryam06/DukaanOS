from dotenv import load_dotenv
load_dotenv()
from app.database.database import SessionLocal
from app.database.models_v2 import Policy
db = SessionLocal()
db.add(Policy(text_original="No new credit for customers more than 30 days overdue",
              rule_type="max_days_overdue", rule_value=30, active=True))
db.commit()
print("policy added")
