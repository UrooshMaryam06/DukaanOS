import unittest
import os
import sys

# Ensure backend directory is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database.database import SessionLocal
from app.database.seed import seed
from app.agent.triage import triage, replay_diff, active_policies
from app.database.models_v2 import Customer, Policy

class TestTriageEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        seed(force_refresh=True)

    def test_customer_risk_profile(self):
        db = SessionLocal()
        try:
            zubair = db.query(Customer).filter(Customer.name.like("%Zubair%")).first()
            self.assertIsNotNone(zubair)
            self.assertGreater(zubair.days_overdue, 30)
            self.assertGreater(zubair.balance_owed, zubair.credit_limit)

            ali = db.query(Customer).filter(Customer.name.like("%Ali%")).first()
            self.assertIsNotNone(ali)
            self.assertEqual(ali.days_overdue, 0)
            self.assertGreaterEqual(ali.on_time_rate, 0.90)
        finally:
            db.close()

    def test_triage_allocation_and_hold(self):
        db = SessionLocal()
        try:
            baseline = triage(db, policies=[], dry_run=True)
            self.assertIsInstance(baseline, list)
            self.assertGreater(len(baseline), 0)

            policies = active_policies(db)
            self.assertGreater(len(policies), 0)
            current = triage(db, policies=policies, dry_run=True)
            self.assertIsInstance(current, list)

            # Some orders should be held under active policies (e.g. Zubair's orders)
            held = [a for a in current if a["action"] == "hold"]
            self.assertGreater(len(held), 0)
        finally:
            db.close()

    def test_replay_diff(self):
        db = SessionLocal()
        try:
            baseline = triage(db, policies=[], dry_run=True)
            policies = active_policies(db)
            current = triage(db, policies=policies, dry_run=True)
            diff = replay_diff(baseline, current)

            self.assertIn("flips", diff)
            self.assertIn("total_risk_avoided", diff)
            self.assertIn("freed_orders_count", diff)
            self.assertGreater(len(diff["flips"]), 0)
            self.assertGreater(diff["total_risk_avoided"], 0)

            # Check that flip explains reason
            first_flip = diff["flips"][0]
            self.assertIn("order_id", first_flip)
            self.assertIn("customer", first_flip)
            self.assertIn("reason", first_flip)
        finally:
            db.close()

if __name__ == "__main__":
    unittest.main()
