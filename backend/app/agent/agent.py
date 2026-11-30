import os
import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import types, errors
from app.database.database import SessionLocal
from app.agent import tools

load_dotenv()
PRIMARY = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
FALLBACKS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash",
             "gemini-3.6-flash", "gemini-3.5-flash"]
RETRYABLE = {429, 500, 503, 504}

SYSTEM = """You are DukaanOS, the operations agent for Kiryana Plus, a wholesale kiryana store in Pakistan.
When asked to review operations:
1. Call find_shortages to see which products cannot cover pending orders.
2. For each shortage, call create_purchase_order with that SKU and shortage amount.
3. Then call flag_unfulfillable_orders for that SKU.
Finish with a short report for the shop owner: what is short, the draft purchase order
(supplier, quantity, cost in PKR), and which customers' orders are waiting on restock.
Never invent numbers; only use what the tools return."""


class AgentUnavailable(Exception):
    pass


def run_agent(goal: str) -> dict:
    db = SessionLocal()
    calls = []
    try:
        def check_stock(sku: str) -> dict:
            """Get current stock, pending order demand and shortage for one product SKU."""
            calls.append("check_stock")
            return tools.check_stock(db, sku)

        def find_shortages() -> dict:
            """List every product whose pending order demand exceeds current stock."""
            calls.append("find_shortages")
            return {"shortages": tools.find_shortages(db)}

        def create_purchase_order(sku: str, shortage: int) -> dict:
            """Create a draft purchase order for a SKU, rounded up to the supplier's minimum order quantity."""
            calls.append("create_purchase_order")
            return tools.create_purchase_order(db, sku, shortage)

        def flag_unfulfillable_orders(sku: str) -> dict:
            """Mark pending orders that cannot be filled from current stock of a SKU as awaiting restock."""
            calls.append("flag_unfulfillable_orders")
            return tools.flag_unfulfillable_orders(db, sku)

        client = genai.Client(
            api_key=os.getenv("GEMINI_API_KEY"),
            http_options=types.HttpOptions(
                timeout=25000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        config = types.GenerateContentConfig(
            system_instruction=SYSTEM,
            tools=[check_stock, find_shortages, create_purchase_order, flag_unfulfillable_orders],
        )
        models = [PRIMARY] + [m for m in FALLBACKS if m != PRIMARY]
        last_error = None
        for model in models:
            print(f"[agent] trying {model}", flush=True)
            try:
                chat = client.chats.create(model=model, config=config)
                response = chat.send_message(goal)
                print(f"[agent] success with {model}", flush=True)
                return {"model": model, "tools_called": calls, "report": response.text}
            except errors.APIError as e:
                last_error = e
                print(f"[agent] {model} failed: {e.code}", flush=True)
                if e.code not in RETRYABLE:
                    raise
            except (httpx.TimeoutException, TimeoutError) as e:
                last_error = e
                print(f"[agent] {model} timed out", flush=True)
        raise AgentUnavailable(f"All models busy: {last_error}")
    finally:
        db.close()
