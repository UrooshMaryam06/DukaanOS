import unittest
import os
import sys
from unittest.mock import patch

# Ensure backend directory is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.agent.multimodal import parse_voice_transcript_or_text, parse_parchi_image

class TestMultimodalEngine(unittest.TestCase):
    def setUp(self):
        client_patch = patch("app.agent.multimodal.get_client", return_value=None)
        client_patch.start()
        self.addCleanup(client_patch.stop)

    def test_parse_voice_order(self):
        # Roman Urdu order
        transcript = "Salam bhae, Zubair Canteen ke liye 10 samosa pack aur 5 biscuits bhej do"
        result = parse_voice_transcript_or_text(transcript)
        self.assertEqual(result["intent"], "create_order")
        self.assertIn("Zubair", result["customer_name"])
        self.assertGreaterEqual(len(result["order_items"]), 1)

    def test_parse_voice_policy(self):
        # Natural language policy creation
        transcript = "Naya rule banao: agar kisi customer ka udhaar 30 din se zyada ho to uska order hold kar do"
        result = parse_voice_transcript_or_text(transcript)
        self.assertEqual(result["intent"], "create_policy")
        self.assertIsNotNone(result.get("policy_rule"))
        self.assertEqual(result["policy_rule"]["rule_type"], "max_days_overdue")
        self.assertEqual(result["policy_rule"]["rule_value"], 30)

    def test_parse_voice_payment(self):
        # Khata payment settlement
        transcript = "Ali Traders ne 5000 rupay cash jama karwa diye hain khata update karo"
        result = parse_voice_transcript_or_text(transcript)
        self.assertEqual(result["intent"], "record_payment")
        self.assertIn("Ali", result["customer_name"])
        self.assertIsNotNone(result.get("payment"))
        self.assertEqual(result["payment"]["amount"], 5000)

    def test_unavailable_vision_does_not_invent_parchi_items(self):
        with patch("app.agent.multimodal.get_client", return_value=None):
            result = parse_parchi_image(image_base64="dGVzdA==")
        self.assertIn("items", result)
        self.assertEqual(result["items"], [])
        self.assertEqual(result["confidence"], 0.0)
        self.assertEqual(result["status"], "needs_review")

if __name__ == "__main__":
    unittest.main()
