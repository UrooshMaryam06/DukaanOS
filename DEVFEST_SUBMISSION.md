# DevFest Pakistan 2026 Buildathon — Official Submission Package
**Hosted by:** Google Developer Group (GDG) Live Pakistan  
**Theme:** *Agents of Change*  
**Submission Deadline:** Friday, December 4, 2026, 11:59 PM PKT  
**Official Form:** [https://forms.gle/ZY1d9yWSscJmVDq97](https://forms.gle/ZY1d9yWSscJmVDq97)  
**Target Category:** Best Local Solution (PKR 100,000 Prize Pool) & General Track

---

## 1. Project Title & Tagline
- **Project Name:** **DukaanOS** (The AI Operating System for Pakistan's Kiryana & Wholesale Shops)
- **Tagline:** Replaces fragmented paper parchis, WhatsApp voice notes, manual Khatas, and inventory guesswork with one unified, agent-driven operating system.
- **Reference Store & Persona:** Ahmed Khan ("Ahmed General Store", Kiryana & Wholesale, F-10 Markaz, Islamabad).

---

## 2. DevFest Submission Form Questions & Tailored Answers

### Question: Project Description
> **Answer to Paste:**
> In Pakistan, over 2 million Kiryana stores and FMCG wholesale distributors manage PKR 1.2+ Trillion in commerce through informal Khata (handwritten paper ledgers) and unstructured WhatsApp voice notes. Store owners like Ahmed Khan face a daily morning crisis: customers with 45+ days overdue credit demand scarce stock on credit, while high-demand paying customers are turned away. DukaanOS is an agentic operating system built specifically for this workflow:
> 1. **Multimodal Ingestion:** Ingests Roman Urdu / Urdu voice notes and paper order slips (*parchis*) using Gemini 1.5/2.0 Flash and Gemini Vision.
> 2. **Khata Credit Risk & Policy Engine:** Automatically evaluates orders against natural-language credit rules (e.g., *"Agar kisi customer ka udhaar 30 din se zyada ho to order hold karo"*).
> 3. **Counterfactual Policy Replay:** Real-time deterministic simulation showing store owners exactly how AI policies prevent bad debt (PKR 6,340 saved instantly) and reallocate scarce stock (Cooking Oil & Frozen Samosas) to solvent buyers.
> 4. **Human-in-the-Loop Approval:** Allows merchants to review and approve/reject orders individually or batch-approve all agent-verified safe orders with one click.
> 5. **Cash Liquidity Safeguard:** Evaluates store cash on hand before drafting or approving supplier purchase orders to prevent merchant insolvency.
> 6. **Bilingual AI Copilot:** Instant shopkeeper assistant answering in Roman Urdu, Urdu, or English with real-time shop database insights (Sales, Khata risk, Stock velocity, Cash position).

### Question: Theme Alignment ("Agents of Change")
> **Answer to Paste:**
> Traditional inventory and ERP software failed Pakistan's kiryana sector because shopkeepers do not type SKUs or sit behind desks. DukaanOS replaces manual, error-prone human record-keeping with an autonomous multi-tool agent. Instead of a passive dashboard, DukaanOS's agent inspects inventory, evaluates customer debt delinquency, executes credit triage policies, drafts supplier purchase orders, and generates WhatsApp notification updates. The agent does real, autonomous work at the core of the business.

### Question: Local Problem Addressed ("Think Local" Award Track)
> **Answer to Paste:**
> DukaanOS tackles the #1 existential threat to Pakistani small merchants: **bad debt default in informal Khata lending**. 
> - Over 80% of wholesale kiryana transactions happen on verbal credit (*udhaar*).
> - Voice notes in Roman Urdu (*"Bhai 2 carton samosay bhej do"* or *"Zubair ka udhaar 30 din se zyada hai maal roko"*) and handwritten Urdu paper chittas (*parchis*) are the primary operating medium.
> - DukaanOS bridges informal Pakistani commerce into the digital age without forcing shopkeepers to change their natural language or habits.

### Question: Google Cloud Credits Proof & Usage (Compulsory)
> **Answer to Paste:**
> - **Credits Used For:** Google Cloud Vertex AI & Google AI Studio (Gemini 2.5 / 1.5 Flash Lite and Gemini Vision APIs) + Cloud Run backend hosting.
> - **How Gemini Was Utilized:**
>   1. **Roman Urdu Voice Note Audio & Transcript Understanding:** Gemini Flash Lite extracts structured order items, customer intents, and credit policy rules from informal bilingual Pakistani speech.
>   2. **Gemini Vision OCR:** Parses noisy camera photos of handwritten paper chits (*kacha parchi*) into validated JSON order payloads.
>   3. **Autonomous Agent Reasoning:** Gemini model dynamically calls tools (`check_inventory`, `evaluate_credit_risk`, `draft_supplier_po`, `send_whatsapp_alert`) to manage store operations.
> - **Proof Screenshot:** *(Attach screenshot of your Google Cloud Billing / Vertex AI credit redemption dashboard showing redeemed DevFest GDP credits).*

---

## 3. Live Judging Pitch Script (Sunday, Dec 6, 2026 - 3 Minutes)

### Phase 1: The Problem (0:00 - 0:45)
> *"Judges, meet Ahmed Khan. Ahmed runs 'Ahmed General Store', a Kiryana and Wholesale business in F-10 Markaz, Islamabad. Every morning at 8:00 AM, Ahmed opens his shutter to 20 WhatsApp voice notes and handwritten paper chits. His biggest challenge? Zubair Canteen wants 4 packs of Frozen Samosas on credit, but Zubair already owes PKR 85,000 and is 45 days late. Meanwhile, Fatima Bakery wants samosas and pays cash, but Ahmed only has 10 packs left. If Ahmed makes the wrong call, his cash dries up, his supplier demands payment, and his business goes under. Today, we solve Ahmed's morning with DukaanOS."*

### Phase 2: Live Agent Demo (0:45 - 2:00)
1. **Show 'سادہ دکان موڈ' (Simple Pakistani Mode):**
   - Click **`[🇵🇰 سادہ دکان موڈ (Simple Dukaan Mode)]`** at the top.
   - Point out: *"For a real Pakistani shopkeeper who cannot speak English or understand charts, here is DukaanOS in pure Urdu. Three giant buttons: 🎙️ بول کر آرڈر لیں (Speak an order), 📄 پرچی کی تصویر لیں (Scan handwritten parchi), and ✅ تمام محفوظ آرڈرز بھیجیں (Dispatch all safe orders). Notice the big red banner: 'زبیر کینٹین کا 85,000 روپے ادھار 45 دن سے پرانا ہے!'. One tap on '⚡ زبیر کا آرڈر روکو اور فاطمہ کو دو' fixes Ahmed's entire morning with no tech barrier."*
2. **Toggle to Advanced Command Center for Judges:** Click `[⚙️ ایڈوانسڈ موڈ]` to show the underlying unified shop OS.
3. **Universal Order Inbox & Multimodal Studio:** Show Roman Urdu voice note: *"Zubair Canteen ka udhaar 30 din se zyada ho chuka hai, jab tak pichla clear na kare aik rupay ka maal nahi dena."* Click **Run Multimodal Parse** — Gemini extracts the policy in seconds.
4. **Parchi OCR:** Click **Scan & Ingest Handwritten Slip** for Fatima Bakery — paper chit becomes digital Order #7.
5. **Order Triage & Replay:** Toggle between **Without Policy** and **With Active Policy**:
   - Point to the green and red pills: *"Notice Zubair Canteen flipped from SERVE to HOLD. PKR 6,340 of bad debt avoided. And because Zubair was held, Ahmed's scarce samosas are freed up and allocated to Fatima Bakery."*
6. **Human-in-the-Loop Decision:** Point to individual `[Approve]` and `[Hold]` buttons per order, and show the `[✓ Batch Approve Safe Orders]` button. When Fatima's order is approved, inventory drops, Khata updates, and today's sales instantly show PKR 4,100!

### Phase 3: Autonomous Restock & AI Copilot (2:00 - 2:45)
7. **Cash Safeguard & POs:** Switch to **SUPPLIERS**. The agent detected that Cooking Oil and Samosas were low, checked cash on hand (PKR 86,000), and drafted POs for Dalda and Dawn Foods without overdrawing liquidity.
8. **Copilot Live DB Chat:** Ask Copilot in Roman Urdu: *"Aaj kitni sale hui?"* or *"Zubair Canteen ka order approve karun ya hold?"*. The agent immediately answers with live database values and risk recommendations.

### Phase 4: Closing & Impact (2:45 - 3:00)
> *"DukaanOS isn't just an ERP; it's an autonomous AI operating system designed for the unbanked, informal retail sector of Pakistan. It saves working capital, eliminates bad debt, and operates natively in the language Pakistani shopkeepers actually speak. Thank you!"*

---

## 4. Architecture & Technical Highlights

```mermaid
flowchart TD
    A["Voice Notes in Roman Urdu / Urdu / Parchi"] --> B["Gemini 2.5 / 1.5 Flash Lite & Gemini Vision"]
    B --> C["FastAPI Autonomous Shop Engine"]
    C --> D["Deterministic Khata Policy Engine"]
    D --> E["Counterfactual Replay Simulator"]
    E --> F["Human-in-the-Loop Order Approval (Individual / Batch)"]
    F --> G["Unified Inventory & Customer Khata Sync"]
    G --> H["Cash Liquidity Check & Supplier PO Generation"]
    H --> I["AI Copilot & WhatsApp Notification Engine"]
```

- **Backend:** FastAPI, SQLAlchemy, SQLite, Pydantic v2.
- **Multimodal AI:** Google Gemini 1.5/2.0 Flash Lite & Gemini Vision with resilient heuristic fallbacks for offline demonstrations.
- **Frontend:** Zero-latency Single Page Application with 6 core navigation tabs, interactive simulator, real-time telemetry, and responsive mobile-ready drawer.
- **Test Suite:** 16/16 automated unit and integration tests passing (`backend/tests/run_tests.py`).

---

## 5. Quick Verification Commands
```powershell
# 1. Run Automated Test Suite (16/16 passing)
backend\venv\Scripts\python.exe backend\tests\run_tests.py

# 2. Launch Live DukaanOS Server
backend\venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload

# 3. Access Command Center UI
# Open http://127.0.0.1:8000/ or http://127.0.0.1:8000/app in your browser
```
