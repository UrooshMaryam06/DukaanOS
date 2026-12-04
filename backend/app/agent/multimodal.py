import os
import re
import json
import base64
from typing import Dict, Any, List, Optional
from google import genai
from google.genai import types
from app.database.models import Product, Order, OrderItem
from app.database.models_v2 import Customer, Policy, LedgerEntry
from app.database.database import SessionLocal

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

def get_client() -> Optional[genai.Client]:
    if not GEMINI_API_KEY or GEMINI_API_KEY == "your_gemini_api_key_here":
        return None
    try:
        return genai.Client(
            api_key=GEMINI_API_KEY,
            http_options=types.HttpOptions(timeout=20000, retry_options=types.HttpRetryOptions(attempts=1))
        )
    except Exception:
        return None


def parse_voice_transcript_or_text(
    text: str,
    audio_bytes: Optional[bytes] = None,
    mime_type: str = "audio/mp3",
    product_catalog: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """Parse Roman Urdu, Urdu or English voice transcript into structured intent (order, policy, payment)."""
    client = get_client()
    catalog = product_catalog or [
        {"sku": "FRZ-SAM-24", "name": "Frozen Samosa Pack (24 pcs)"},
        {"sku": "FRZ-FRY-25", "name": "French Fries 2.5kg"},
        {"sku": "SNK-CHP-12", "name": "Masala Chips (Box)"},
        {"sku": "SNK-NIM-400", "name": "Nimko Mix 400g"},
        {"sku": "BIS-CRM-12", "name": "Cream Biscuits Carton"},
        {"sku": "DRK-COL-6", "name": "Coke Carton"},
        {"sku": "DRK-WAT-12", "name": "Mineral Water 500ml"},
        {"sku": "BAS-OIL-5L", "name": "Cooking Oil 5L"},
        {"sku": "BAS-TEA-430", "name": "Tapal Danedar Tea 430g"},
        {"sku": "BAS-SUG-1K", "name": "Sugar 1kg"},
        {"sku": "BAS-SRF-1K", "name": "Surf Excel Detergent 1kg"},
        {"sku": "SNK-SHN-MAS", "name": "Shan Biryani Masala"},
    ]
    product_list = "\n".join(f"- {p['sku']}: {p['name']}" for p in catalog)
    raw_prompt = f"""
You are the AI assistant for DukaanOS, a retail operating system for Pakistani shops (kiryana/wholesale).
Analyze the following shopkeeper or customer speech transcript (often in Roman Urdu, Urdu, or English).

Transcript: "{text}"

Available Products SKUs & Names (match only to this catalog):
{product_list}

Common Customers:
- Ali Traders, Zubair Canteen, Fatima Bakery, Hira Cafe, Bilal Traders, Noor Mart, Tariq Snacks

Return valid JSON with:
{{
  "intent": "create_order" | "create_policy" | "record_payment" | "general_inquiry",
  "customer_name": "string (or null)",
  "language_detected": "Roman Urdu" | "Urdu" | "English",
  "confidence": float (0.0 to 1.0),
  "order_items": [
    {{"sku": "FRZ-SAM-24", "quantity": 3, "product_name": "Frozen Samosa Pack (24 pcs)"}}
  ],
  "policy_rule": {{
    "rule_type": "max_days_overdue" | "max_balance" | "min_on_time_rate" | "customer_hold",
    "rule_value": float,
    "target": "all" | "customer name",
    "explanation": "Human readable rule explanation in English"
  }},
  "payment": {{
    "amount": float,
    "note": "string"
  }},
  "summary": "Short 1-line summary in English and Roman Urdu"
}}
Respond ONLY with the JSON object.
"""
    if client:
        try:
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=raw_prompt
            )
            clean = re.sub(r"^```json\s*|\s*```$", "", response.text.strip(), flags=re.MULTILINE)
            return json.loads(clean)
        except Exception as e:
            print(f"[multimodal] Gemini parse error: {e}. Falling back to heuristic parser.")

    # Robust Heuristic Fallback
    t_lower = text.lower()
    
    # 1. Check if policy rule
    if any(w in t_lower for w in ["din", "day", "overdue", "roko", "credit", "udhaar", "rule", "policy", "band"]):
        m_days = re.search(r"(\d+)\s*(?:days?|din|dino)", t_lower) or re.search(r"(\d+)", t_lower)
        days = int(m_days.group(1)) if m_days else 30
        
        target = _customer_in_text(t_lower) or "all"
        
        return {
            "intent": "create_policy",
            "customer_name": target if target != "all" else None,
            "language_detected": "Roman Urdu",
            "confidence": 0.95,
            "order_items": [],
            "policy_rule": {
                "rule_type": "max_days_overdue",
                "rule_value": days,
                "target": target,
                "explanation": f"Block credit orders for customers more than {days} days overdue."
            },
            "payment": None,
            "summary": f"Policy created: Stop credit if overdue exceeds {days} days."
        }

    # 2. Check if payment
    m_payment = re.search(r"(?:jama|paid|diye|payment|ada|wasool)[\s\w]*?(\d+[\d,]*)", t_lower) or re.search(r"(\d+[\d,]*)\s*(?:hazar|rupay|rs|pkr)", t_lower)
    if m_payment and any(w in t_lower for w in ["jama", "diye", "paid", "payment", "wasool"]):
        amt_str = m_payment.group(1).replace(",", "")
        amt = float(amt_str)
        target = _customer_in_text(t_lower)
        return {
            "intent": "record_payment",
            "customer_name": target,
            "language_detected": "Roman Urdu",
            "confidence": 0.92,
            "order_items": [],
            "policy_rule": None,
            "payment": {
                "amount": amt,
                "note": f"Khata payment received: {text}"
            },
            "summary": f"Received PKR {amt:,.0f} payment from {target}."
        }

    # 3. Create an order only when the transcript contains identifiable products and quantities.
    items = []
    aliases = [
        ("FRZ-SAM-24", ("samosa", "samose")),
        ("FRZ-FRY-25", ("french fries", "fries")),
        ("SNK-CHP-12", ("chips",)),
        ("SNK-NIM-400", ("nimko",)),
        ("BIS-CRM-12", ("biscuits", "biscuit")),
        ("DRK-COL-6", ("coke", "cola")),
        ("DRK-WAT-12", ("water",)),
        ("BAS-OIL-5L", ("oil", "dalda", "sufi")),
        ("BAS-TEA-430", ("tapal", "chai", "tea")),
        ("BAS-SUG-1K", ("cheeni", "sugar")),
        ("BAS-SRF-1K", ("surf",)),
        ("SNK-SHN-MAS", ("biryani masala", "shan masala")),
    ]
    catalog_names = {product["sku"]: product["name"] for product in catalog}
    for sku, product_aliases in aliases:
        if sku not in catalog_names:
            continue
        for alias in product_aliases:
            match = re.search(
                rf"\b(\d+)\s*(?:(?:cartons?|packs?|packets?|boxes|box|dabba|tins?|kg|bottles?|pcs)\s*)?{re.escape(alias)}\b",
                t_lower,
            )
            if match:
                items.append({"sku": sku, "quantity": int(match.group(1)), "product_name": catalog_names[sku]})
                break

    items_desc = ", ".join(f"{it['quantity']}x {it['product_name']}" for it in items)
    return {
        "intent": "create_order" if items else "general_inquiry",
        "customer_name": _customer_in_text(t_lower),
        "language_detected": "Roman Urdu",
        "confidence": 0.8 if items and _customer_in_text(t_lower) else 0.45 if items else 0.0,
        "order_items": items,
        "policy_rule": None,
        "payment": None,
        "summary": f"Order items detected ({items_desc}); customer identification required." if items and not _customer_in_text(t_lower)
        else f"New order parsed for {_customer_in_text(t_lower)}: {items_desc}" if items
        else "No products and quantities could be identified. Please review the transcript."
    }


def _customer_in_text(text: str) -> Optional[str]:
    customers = [
        "Ali Traders", "Zubair Canteen", "Fatima Bakery", "Hira Cafe",
        "Bilal Traders", "Noor Mart", "Tariq Snacks",
    ]
    return next((name for name in customers if name.lower() in text), None)



def parse_parchi_image(
    image_base64: str,
    mime_type: str = "image/jpeg",
    product_catalog: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """Parse handwritten Urdu/English paper invoice slip (parchi) using Gemini Vision."""
    client = get_client()
    clean_b64 = image_base64.split(",")[-1] if "," in image_base64 else image_base64
    catalog = product_catalog or []
    product_list = "\n".join(f"- {p['sku']}: {p['name']}" for p in catalog)
    prompt = """
You are an expert OCR and retail operations AI for Pakistani Kiryana shops.
Look at this handwritten order slip / parchi.
Extract:
1. Customer Name (e.g. Fatima Bakery, Zubair Canteen, Ali Traders)
2. List of items with estimated quantities
3. Match items only to the available product catalog below. If a match is uncertain, use a null SKU and preserve the handwritten item name.

Return strictly valid JSON:
{
  "customer_name": "string",
  "document_type": "handwritten_parchi",
  "notes": "string",
  "confidence": 0.0,
  "items": [
    {"sku": "SKU or null", "quantity": 4, "detected_name": "handwritten item name"}
  ]
}
""".replace("the available product catalog below", f"the available product catalog below:\n{product_list}")
    if client:
        try:
            image_part = types.Part.from_bytes(data=base64.b64decode(clean_b64), mime_type=mime_type)
            res = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=[image_part, prompt]
            )
            raw = re.sub(r"^```json\s*|\s*```$", "", res.text.strip(), flags=re.MULTILINE)
            parsed = json.loads(raw)
            parsed["items"] = parsed.get("items") if isinstance(parsed.get("items"), list) else []
            parsed["confidence"] = max(0.0, min(1.0, float(parsed.get("confidence", 0.5))))
            parsed["status"] = "understood" if parsed["items"] else "needs_review"
            return parsed
        except Exception as e:
            print(f"[multimodal] Image OCR error: {e}")

    return {
        "customer_name": "",
        "document_type": "handwritten_parchi",
        "notes": "The handwriting could not be read confidently. Please review and enter the items.",
        "items": [],
        "confidence": 0.0,
        "status": "needs_review",
    }
