import unittest
import os
import sys
from unittest.mock import patch
from fastapi import HTTPException

# Ensure backend directory is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database.seed import seed
from app.routes_v2 import (
    get_state,
    get_triage,
    copilot_chat,
    CopilotIn,
    parse_policy,
    confirm_policy,
    toggle_policy,
    delete_policy,
    record_khata_payment,
    approve_individual_order,
    create_order,
    OrderCreateIn,
    OrderItemIn,
    approve_purchase_order as approve_po,
    simulate_whatsapp_incoming,
    process_voice_note,
    process_parchi_slip,
    TextIn,
    RuleIn,
    PaymentIn,
    WhatsAppSendIn,
    VoiceNoteIn,
    ParchiIn
)

class TestApiEndpointsDirect(unittest.TestCase):
    def setUp(self):
        seed(force_refresh=True)

    def test_state_endpoint(self):
        data = get_state()
        self.assertIn("cash", data)
        self.assertIn("customers", data)
        self.assertIn("products", data)
        self.assertIn("orders", data)
        self.assertIn("purchase_orders", data)
        self.assertIn("recent_actions", data)
        self.assertGreaterEqual(data["cash"], 0)
        self.assertIn("metrics", data)
        self.assertGreater(data["metrics"]["pending_orders"], 0)
        self.assertEqual(data["metrics"]["today_sales"], 11920)

    def test_order_partial_fulfillment_is_persisted_and_used_by_copilot(self):
        before = get_state()
        result = approve_individual_order(2)
        self.assertEqual(result["status"], "partial")

        after = get_state()
        bilal = next(customer for customer in after["customers"] if customer["name"] == "Bilal Traders")
        self.assertEqual(bilal["owed"], 25320)
        self.assertEqual(after["metrics"]["today_sales"], before["metrics"]["today_sales"] + 6820)
        self.assertEqual(after["metrics"]["pending_orders"], before["metrics"]["pending_orders"] - 1)
        order = next(order for order in after["orders"] if order["id"] == 2)
        self.assertEqual(order["status"], "partial")
        self.assertEqual(order["fulfilled_amount"], 6820)
        self.assertEqual(order["items"][-1]["remaining_qty"], 1)
        self.assertEqual(get_state()["metrics"]["today_sales"], after["metrics"]["today_sales"])

        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            sales = copilot_chat(CopilotIn(message="How much did I sell today?"))
            khata = copilot_chat(CopilotIn(message="How much does Bilal Traders owe?"))
        self.assertIn("18,740", sales["reply"])
        self.assertIn("25,320", khata["reply"])

    def test_zero_values_are_preserved_and_demo_reset_restores_seed(self):
        from app.database.database import SessionLocal
        from app.database.models import Inventory, Order
        from app.database.models_v2 import CashPosition, Customer

        db = SessionLocal()
        try:
            db.query(CashPosition).first().cash_on_hand = 0
            for inventory in db.query(Inventory).all():
                inventory.quantity = 0
            for customer in db.query(Customer).all():
                customer.balance_owed = 0
            db.query(Order).filter(Order.status == "pending").update({"status": "held"})
            db.commit()
        finally:
            db.close()

        zero_state = get_state()
        self.assertEqual(zero_state["cash"], 0)
        self.assertEqual(zero_state["metrics"]["outstanding_udhaar"], 0)
        self.assertEqual(zero_state["metrics"]["pending_orders"], 0)
        self.assertTrue(all(product["inventory_qty"] == 0 for product in zero_state["products"]))
        self.assertTrue(all(product["suggested_restock_qty"] == 0 for product in zero_state["products"]))
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            cash_reply = copilot_chat(CopilotIn(message="How much cash do I have?"))
            queue_reply = copilot_chat(CopilotIn(message="How many pending orders do I have?"))
        self.assertIn("Rs. 0", cash_reply["reply"])
        self.assertIn("0 orders", queue_reply["reply"])

        seed(force_refresh=True)
        reset_state = get_state()
        self.assertEqual(reset_state["cash"], 84650)
        self.assertEqual(reset_state["metrics"]["pending_orders"], 5)

    def test_triage_endpoint(self):
        data = get_triage()
        self.assertIn("flips", data)
        self.assertIn("baseline", data)
        self.assertIn("current", data)
        self.assertIn("total_risk_avoided", data)
        self.assertGreater(data["total_risk_avoided"], 0)

    def test_policy_parse_confirm_toggle_delete(self):
        # 1. Parse natural language policy
        parsed = parse_policy(TextIn(text="Agar kisi customer ka udhaar 20 din se zyada ho to order hold kardo"))
        self.assertEqual(parsed["type"], "max_days_overdue")
        self.assertEqual(parsed["value"], 20.0)

        # 2. Confirm policy
        confirm_res = confirm_policy(RuleIn(
            text="Overdue 20 days hold",
            type="max_days_overdue",
            value=20.0,
            target="all",
            action="hold"
        ))
        self.assertIn("policies", confirm_res)
        policy_id = confirm_res["policies"][-1]["id"]

        # 3. Toggle policy
        toggle_res = toggle_policy(policy_id)
        self.assertFalse(toggle_res["active"])

        # 4. Delete policy
        del_res = delete_policy(policy_id)
        self.assertEqual(del_res["deleted"], policy_id)

    def test_khata_payment_and_cash_flow(self):
        state_before = get_state()
        initial_cash = state_before["cash"]
        target_cust = state_before["customers"][0]
        customer_name = target_cust["name"]
        initial_owed = target_cust["owed"]

        pay_data = record_khata_payment(PaymentIn(
            customer_name=customer_name,
            amount=2000.0,
            note="Partial settlement test"
        ))
        self.assertEqual(pay_data["customer"], customer_name)
        self.assertEqual(pay_data["new_balance"], initial_owed - 2000.0)

        state_after = get_state()
        self.assertEqual(state_after["cash"], initial_cash + 2000.0)
        self.assertEqual(state_after["metrics"]["payments_received_today"], 2000.0)

    def test_purchase_order_approval(self):
        state = get_state()
        pos = state["purchase_orders"]
        if pos:
            target_po = next(po for po in pos if "Sufi Oil" in po["supplier"])
            po_id = target_po["id"]

            res_data = approve_po(po_id)
            self.assertTrue(res_data["success"])
            self.assertEqual(res_data["po_id"], po_id)
            self.assertEqual(res_data["status"], "received")
            state_after = get_state()
            self.assertEqual(state_after["cash"], 84650.0 - target_po["total_cost"])
            oil = next(product for product in state_after["products"] if product["sku"] == "BAS-OIL-5L")
            self.assertEqual(oil["inventory_qty"], 21)

    def test_whatsapp_simulator_incoming(self):
        data = simulate_whatsapp_incoming(WhatsAppSendIn(
            customer_name="Zubair Canteen",
            message="Salam bhai, 2 carton samosay bhej dein aaj lazmi"
        ))
        self.assertIn("agent_reply", data)
        reply_lower = data["agent_reply"].lower()
        self.assertTrue("khata" in reply_lower or "balance" in reply_lower or "hold" in reply_lower or "wapsi" in reply_lower or "overdue" in reply_lower)

    def test_multimodal_voice_and_parchi(self):
        with patch("app.agent.multimodal.get_client", return_value=None):
            voice_res = process_voice_note(VoiceNoteIn(
                text="Ali Traders ne 3000 rupay ada kiye"
            ))
        self.assertIn("action_result", voice_res)

        with self.assertRaises(HTTPException):
            process_parchi_slip(ParchiIn(preset_id="parchi_fatima"))

        order = create_order(OrderCreateIn(
            customer_name="Bilal Traders",
            items=[OrderItemIn(sku="DRK-COL-6", quantity=1)],
            source="parchi",
            image_base64="data:image/jpeg;base64,dGVzdA==",
            filename="test-parchi.jpg",
        ))
        self.assertEqual(order["status"], "pending")
        persisted = next(item for item in get_state()["orders"] if item["id"] == order["id"])
        self.assertEqual(persisted["source_image"], "data:image/jpeg;base64,dGVzdA==")
        self.assertEqual(persisted["source_filename"], "test-parchi.jpg")

    def test_individual_order_approval_and_rejection(self):
        """Test individual order approval, individual hold, and batch safe approval."""
        from app.routes_v2 import (
            approve_individual_order,
            reject_individual_order,
            approve_all_recommended_orders,
            RejectOrderIn,
            reject_purchase_order,
            approve_all_purchase_orders
        )
        # 1. Test individual approval
        before = get_state()
        appr_res = approve_individual_order(order_id=2)
        self.assertEqual(appr_res["status"], "partial")
        self.assertEqual(appr_res["id"], 2)
        after = get_state()
        self.assertEqual(appr_res["fulfilled_amount"], 6820)
        self.assertEqual(after["metrics"]["today_sales"], before["metrics"]["today_sales"] + 6820)
        bilal = next(customer for customer in after["customers"] if customer["name"] == "Bilal Traders")
        self.assertEqual(bilal["owed"], 18500 + 6820)
        self.assertEqual(after["metrics"]["pending_orders"], before["metrics"]["pending_orders"] - 1)
        stock = {product["sku"]: product["inventory_qty"] for product in after["products"]}
        self.assertEqual(stock["DRK-COL-6"], 16)
        self.assertEqual(stock["BAS-SRF-1K"], 19)
        self.assertEqual(stock["BIS-CRM-12"], 0)

        # 2. Test individual rejection/hold
        rej_res = reject_individual_order(order_id=1, payload=RejectOrderIn(reason="Severe default risk"))
        self.assertEqual(rej_res["status"], "held")
        self.assertEqual(rej_res["id"], 1)

        # 3. Test batch approval of safe recommended orders
        batch_res = approve_all_recommended_orders()
        self.assertIn("approved_count", batch_res)
        self.assertIn("total_pkr", batch_res)

        # 4. Test PO rejection and batch approval
        state = get_state()
        pos = state.get("purchase_orders", [])
        if pos:
            target_po_id = pos[0]["id"]
            po_rej = reject_purchase_order(po_id=target_po_id)
            self.assertEqual(po_rej["status"], "cancelled")

        po_batch = approve_all_purchase_orders()
        self.assertIn("approved_count", po_batch)
        self.assertIn("total_cost", po_batch)

    def test_auth_and_copilot_endpoints(self):
        """Test shop authentication, 1-click judge demo login, and Copilot live DB chat."""
        from app.routes.auth import demo_login, signup, SignupRequest
        from app.database.database import SessionLocal
        
        db = SessionLocal()
        try:
            # 1. Test Demo Login for Judges
            demo_res = demo_login(db)
            self.assertEqual(demo_res["status"], "success")
            self.assertEqual(demo_res["user"]["email"], "ahmed@dukaanos.pk")
            self.assertEqual(demo_res["shop"]["name"], "Ahmed General Store")
            self.assertIn("token", demo_res)

            # 2. Test Onboarding Signup
            signup_res = signup(SignupRequest(
                shop_name="Anarkali Mart",
                full_name="Kashif Ali",
                email="kashif@dukaanos.pk",
                phone="0300-9988771",
                password="password123",
                city="Lahore"
            ), db)
            self.assertEqual(signup_res["shop"]["name"], "Anarkali Mart")
            self.assertEqual(signup_res["user"]["full_name"], "Kashif Ali")

            # 3. Test Copilot Live DB Chat
            with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
                sales_chat = copilot_chat(CopilotIn(message="How much did I sell today?"))
            self.assertIn("reply", sales_chat)
            self.assertIn("Sales", sales_chat["reply"])
            with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
                pending_chat = copilot_chat(CopilotIn(message="How many pending orders do I have?"))
            self.assertIn("5 orders", pending_chat["reply"])

            with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
                zubair_chat = copilot_chat(CopilotIn(message="Zubair Canteen ka kya status hai?"))
            self.assertIn("reply", zubair_chat)
            self.assertIn("Zubair", zubair_chat["reply"])

            with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
                stock_chat = copilot_chat(CopilotIn(message="Konsa stock khatam hone wala hai?"))
            self.assertIn("reply", stock_chat)
            self.assertIn("Stock", stock_chat["reply"])
        finally:
            db.close()

if __name__ == "__main__":
    unittest.main()
