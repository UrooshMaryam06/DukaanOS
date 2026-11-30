import os
from dotenv import load_dotenv
from google import genai
from google.genai import types
from app.database.database import SessionLocal
from app.agent import tools

load_dotenv()
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

SYSTEM = """You are DukaanOS, the operations agent for Kiryana Plus, a wholesale kiryana store in Pakistan.
When asked to review operations:
1. Call find_shortages to see which products cannot cover pending orders.
2. For each shortage, call create_purchase_order with that SKU and shortage amount.
3. Then call flag_unfulfillable_orders for that SKU.
Finish with a short report for the shop owner: what is short, the draft purchase order
(supplier, quantity, cost in PKR), and which customers' orders are waiting on restock.
Never invent numbers; only use what the tools return."""


def run_agent(goal: str) -> str:
    db = SessionLocal()
    try:
        def check_stock(sku: str) -> dict:
            """Get current stock, pending order demand and shortage for one product SKU."""
            return tools.check_stock(db, sku)

        def find_shortages() -> dict:
            """List every product whose pending order demand exceeds current stock."""
            return {"shortages": tools.find_shortages(db)}

        def create_purchase_order(sku: str, shortage: int) -> dict:
            """Create a draft purchase order for a SKU, rounded up to the supplier's minimum order quantity."""
            return tools.create_purchase_order(db, sku, shortage)

        def flag_unfulfillable_orders(sku: str) -> dict:
            """Mark pending orders that cannot be filled from current stock of a SKU as awaiting restock."""
            return tools.flag_unfulfillable_orders(db, sku)

        client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
        response = client.models.generate_content(
            model=MODEL,
            contents=goal,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM,
                tools=[check_stock, find_shortages, create_purchase_order,
                       flag_unfulfillable_orders],
            ),
        )
        return response.text
    finally:
        db.close()
