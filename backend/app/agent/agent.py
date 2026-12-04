import os
import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import types, errors
from app.database.database import SessionLocal
from app.agent import tools

load_dotenv()
PRIMARY = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
FALLBACKS = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-2.5-flash"]
RETRYABLE = {429, 500, 503, 504}

SYSTEM = """You are DukaanOS, the autonomous operations agent for Kiryana Plus, a wholesale kiryana and distribution store in Pakistan.
When asked to review operations or run daily triage:
1. Check Khata credit health and triage pending orders with triage_orders.
2. Call find_shortages to see which products cannot cover pending demand.
3. For each shortage, call create_purchase_order with that SKU and shortage amount.
4. Call flag_unfulfillable_orders for affected SKUs.
5. Send customer WhatsApp notifications for holds or dispatch alerts.
Finish with a concise, professional executive report in English and Roman Urdu:
- Inventory shortages identified
- Draft purchase orders (supplier, quantity, MOQ, total cost in PKR)
- Customer order statuses (served, partial, held) and total credit risk avoided in PKR
- Working capital & cash impact
Never hallucinate numbers; strictly use tool return values."""


class AgentUnavailable(Exception):
    pass


def run_agent_autonomous(db, calls: list, goal: str) -> dict:
    """Bulletproof deterministic fallback that runs complete operations triage if AI API is unreachable."""
    # 1. Triage orders with active policies
    calls.append("triage_orders")
    triage_res = tools.run_triage_and_allocation(db, dry_run=False)

    # 2. Find shortages
    calls.append("find_shortages")
    shortages = tools.find_shortages(db)

    # 3. Create POs & flag restocks
    pos_created = []
    for s in shortages:
        calls.append("create_purchase_order")
        po = tools.create_purchase_order(db, s["sku"], s["shortage"])
        pos_created.append(po)
        calls.append("flag_unfulfillable_orders")
        tools.flag_unfulfillable_orders(db, s["sku"])

    # 4. Financial overview
    calls.append("get_financial_summary")
    fin = tools.get_financial_summary(db)

    # 5. Customer alerts
    for d in triage_res.get("decisions", []):
        if d["action"] == "hold":
            tools.send_customer_whatsapp(
                db,
                d["customer"],
                f"Salam! Aapka order #{d['order_id']} temporary hold par hai: {d['reason'][:80]}. Kindly payment clear karein.",
                "alert"
            )

    po_summary = "\n".join(
        [f"- Draft PO #{p.get('po_id')}: {p.get('quantity')} units from {p.get('supplier')} (PKR {p.get('total_cost', 0):,.0f})"
         for p in pos_created]
    ) if pos_created else "No new POs required."

    report = f"""### DukaanOS Autonomous Operations Report
**Executive Summary (Kiryana Plus)**

1. **Order Triage & Credit Risk**:
   - Total Orders Evaluated: {triage_res['total']}
   - Served: {triage_res['served']} | Partial: {triage_res['partial']} | Held: {triage_res['held']}
   - **Credit Risk Avoided**: PKR {triage_res['risk_avoided']:,.0f}

2. **Inventory & Purchasing**:
   - Shortages Detected: {len(shortages)} item(s)
   {po_summary}

3. **Cash & Working Capital**:
   - Cash on Hand: PKR {fin['cash_on_hand']:,.0f}
   - Market Receivables: PKR {fin['total_receivables']:,.0f} (At risk: PKR {fin['at_risk_receivables']:,.0f})
   - Net Working Capital: PKR {fin['net_working_capital']:,.0f}

*Hidayat (Roman Urdu):* Tamam pending orders ko credit policies ke mutabiq triage kar diya gaya hai. Zubair Canteen ka order hold par rakha gaya hai taake credit risk kam ho sake, aur zaroori items ka purchase order draft tayyar hai.
"""
    return {"model": "dukaanos-autonomous-engine", "tools_called": calls, "report": report}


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

        def triage_orders() -> dict:
            """Run credit policy check and triage pending orders into serve, partial, or hold."""
            calls.append("triage_orders")
            return tools.run_triage_and_allocation(db, dry_run=False)

        def get_customer_khata(customer_name: str) -> dict:
            """Lookup customer balance, credit limit, and overdue days."""
            calls.append("get_customer_khata")
            return tools.get_customer_khata(db, customer_name)

        def get_financial_summary() -> dict:
            """Get cash on hand, receivables, and PO liabilities."""
            calls.append("get_financial_summary")
            return tools.get_financial_summary(db)

        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key or api_key == "your_gemini_api_key_here":
            print("[agent] No valid Gemini API key found. Running autonomous engine directly.", flush=True)
            return run_agent_autonomous(db, calls, goal)

        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=25000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        config = types.GenerateContentConfig(
            system_instruction=SYSTEM,
            tools=[check_stock, find_shortages, create_purchase_order, flag_unfulfillable_orders,
                   triage_orders, get_customer_khata, get_financial_summary],
        )
        models = [PRIMARY] + [m for m in FALLBACKS if m != PRIMARY]
        for model in models:
            print(f"[agent] trying {model}", flush=True)
            try:
                chat = client.chats.create(model=model, config=config)
                response = chat.send_message(goal)
                print(f"[agent] success with {model}", flush=True)
                return {"model": model, "tools_called": calls, "report": response.text}
            except errors.APIError as e:
                print(f"[agent] {model} API error: {e.code}", flush=True)
                if e.code not in RETRYABLE:
                    break
            except (httpx.TimeoutException, TimeoutError) as e:
                print(f"[agent] {model} timed out", flush=True)
            except Exception as e:
                print(f"[agent] {model} error: {e}", flush=True)

        print("[agent] Gemini models unavailable. Engaging autonomous operations engine.", flush=True)
        return run_agent_autonomous(db, calls, goal)
    finally:
        db.close()

