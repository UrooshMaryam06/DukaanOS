# 🏪 DukaanOS: Autonomous Retail & Wholesale Operating System

> **Built for Pakistani Kiryana, Wholesale, and Distribution Businesses**  
> *Powered by Gemini 3.5 & Gemini 3.8 Multimodal AI with Autonomous Khata-Risk Mitigation*

---

## 💡 The Problem

In Pakistan and South Asia, small and medium FMCG wholesale distributors and Kiryana stores operate under extreme friction:
1. **The Khata Trap (Informal Credit)**: Over 70% of retail sales occur on informal credit (*Udhaar/Khata*). Shopkeepers blindly allocate scarce inventory to chronically overdue accounts, trapping working capital and causing cash flow crises.
2. **Channel Fragmentation**: Orders arrive in **Roman Urdu voice notes** on WhatsApp, **crumpled handwritten paper slips (*Parchis*)**, phone calls, and walk-ins.
3. **Traditional ERPs Fail**: SAP, Odoo, or generic POS systems are too rigid, text-heavy, English-only, and completely unaware of Pakistani merchant realities (MOQs, cash constraints, customer credit disputes).

---

## ⚡ The Solution: DukaanOS

**DukaanOS is not a passive dashboard or a chatbot—it is an autonomous operations agent** that orchestrates inventory, cash, and receivables in real time:

- 🎙️ **Multimodal Voice & Parchi Ingestion**: Transcribes Roman Urdu speech notes ("*Zubair ke liye 10 samosa pack aur 5 biscuits bhej do*") and uses **Gemini Vision OCR** to convert messy handwritten bills into structured digital orders.
- 🛡️ **Autonomous Stock Rationing & Khata Triage**: When inventory is scarce, DukaanOS doesn't just do FIFO. It checks debtor health, days overdue, and payment reliability—rationing stock away from defaulting customers to loyal, prompt-paying merchants.
- 🔄 **Explainable Policy Replay Engine ("The Flip Machine")**: Create business rules in natural language (e.g. "*Hold credit orders for customers more than 30 days overdue*"). DukaanOS runs before-and-after counterfactual simulations showing exactly which orders flipped, why, and **how many PKR in credit risk was avoided**.
- 💬 **WhatsApp Operations Simulator**: Proactively notifies customers on WhatsApp in Roman Urdu. Prompt payers receive dispatch confirmations; overdue debtors automatically receive courteous debt-hold notices.
- 💰 **Autonomous Cash-Aware Purchasing**: Drafts supplier Purchase Orders with automatic **Minimum Order Quantity (MOQ)** rounding, bounded by live cash-on-hand to avoid overextending the store's reserves.

---

## 🏗️ Architecture & Tech Stack

```mermaid
flowchart TD
    subgraph Channels ["Incoming Channels"]
        VN["🎙️ Roman Urdu Voice Notes"]
        PC["📄 Handwritten Paper Bills (Parchi OCR)"]
        WA["💬 WhatsApp Customer Inquiries"]
    end

    subgraph Multimodal ["Multimodal AI Engine (Gemini)"]
        G_Audio["Gemini 3.5 Flash Audio & NLP"]
        G_Vision["Gemini Vision Document OCR"]
        G_Fallback["Resilient Heuristic Fallbacks (100% Uptime)"]
    end

    subgraph CoreEngine ["DukaanOS Autonomous Core"]
        RiskEngine["🛡️ Khata Credit Risk Radar"]
        TriageEngine["⚖️ Stock Rationing & Allocation"]
        ReplayEngine["🔄 Counterfactual Policy Replay"]
        POEngine["📦 Cash-Bounded PO Engine (MOQs)"]
    end

    subgraph Storage ["Unified State & Persistence"]
        DB[("PostgreSQL / SQLite Auto-Fallback")]
    end

    subgraph UI ["Experience Layer"]
        SPA["⚡ Dark-Mode Modern SPA (Plus Jakarta Sans)"]
    end

    Channels --> Multimodal
    Multimodal --> CoreEngine
    CoreEngine <--> Storage
    CoreEngine --> SPA
```

- **Backend**: FastAPI 0.115+, SQLAlchemy 2.0, Pydantic v2
- **Database**: Zero-dependency SQLite auto-fallback (`dukaanos.db`) with production PostgreSQL support
- **AI / LLM**: Google Gemini 3.5 Flash Lite & Gemini 3.8 Flash (`google-genai` SDK) with robust deterministic fallbacks for high-availability hackathon presentation
- **Frontend**: Clean, dark-themed Single-Page Application (HTML5, Tailwind-grade CSS, modern iconography, real-time reactive updates)

---

## 🚀 Quickstart Guide

### 1. Prerequisites
- Python 3.10+
- (Optional) Docker for PostgreSQL, or run zero-config SQLite out of the box!

### 2. Setup Virtual Environment
```bash
cd backend
python -m venv venv

# Windows:
.\venv\Scripts\activate

# Linux/macOS:
source venv/bin/activate

pip install -r requirements.txt
```

### 3. Environment Variables (`backend/.env`)
```ini
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
DATABASE_URL=sqlite:///dukaanos.db
```

### 4. Run the Master Verification Suite
```bash
python tests/run_tests.py
```
*Expected: 16/16 tests pass successfully in ~4 seconds.*

### 5. Launch the Application
```bash
uvicorn app.main:app --reload --port 8000
```
Open your browser to:
👉 **[http://localhost:8000/](http://localhost:8000/)** (or `http://localhost:8000/app`)

---

## 🎬 3-Minute Winning Demo Script (For Judges)

### Minute 1: The Problem & The Kiryana Setup
1. **Show the Dashboard**: Point out the live business state of *Kiryana Plus (Lahore/Karachi)*.
2. **Highlight the Crisis**: Look at the Khata Credit Radar:
   - **Ali Traders** is a healthy customer (0 days overdue, 95% on-time).
   - **Zubair Canteen** owes **PKR 85,000** and is **45 days overdue**!
3. **The Conflict**: Show the inventory—only **10 packs of Frozen Samosas** left in stock, but pending orders total **14 packs**. Normal ERPs would serve Zubair first just because his order came in earlier!

### Minute 2: Multimodal Ingestion & Policy Creation
1. **Multimodal Studio**:
   - Click the preset: **"Voice Rule: Halt credit for Zubair (Roman Urdu)"** or click the Microphone.
   - DukaanOS parses: *"Zubair Canteen ka udhaar 30 din se zyada ho chuka hai..."* into a structured policy: `max_days_overdue: 30`.
2. **The "Flip" & Replay Diff (The WOW Moment)**:
   - Switch to **Policy & Replay Diff**.
   - Show the live counterfactual diff:
     - Zubair Canteen's order flipped from `serve` ➡️ `HOLD` (**PKR 6,340 credit risk avoided**).
     - Fatima Bakery & Hira Cafe flipped from `partial` ➡️ `SERVE` (**Stock freed for prompt payers**).

### Minute 3: WhatsApp Simulator & Autonomous Purchasing
1. **WhatsApp Simulator**:
   - Send incoming order from Zubair Canteen: *"Salam bhai, 2 carton samosay bhej dein aaj lazmi"*.
   - Watch DukaanOS auto-reply in courteous Roman Urdu: holds the order, states the overdue balance of PKR 85,000, and requests settlement.
2. **Settle Payment**:
   - In Khata Radar, click **"Settle"** on Ali Traders for PKR 5,000.
   - Watch store cash instantly increase to PKR 25,000!
3. **Autonomous Purchasing**:
   - Switch to **Purchasing**. Notice low-stock items are grouped by supplier with MOQ rounding.
   - Click **"Approve PO"**—cash is deducted, stock replenished, and audit logs recorded.

---

## 📊 Summary of Test Coverage

Run the end-to-end automated tests:
```bash
python backend/tests/run_tests.py
```
- `test_triage.py`: Tests stock rationing algorithms, policy holds, and counterfactual replay diffs.
- `test_multimodal.py`: Tests Roman Urdu audio/text intent parsing, handwritten bill OCR, and deterministic fallback safety.
- `test_api_endpoints.py`: Verifies state polling, triage generation, policy CRUD & toggles, Khata payments, PO approvals, and WhatsApp simulation.

---

## 🏆 Why DukaanOS Wins
| Feature | Traditional ERP / POS | Generic AI Chatbot | DukaanOS |
| :--- | :---: | :---: | :---: |
| **Roman Urdu Voice Understanding** | ❌ | ⚠️ Text only | ✅ Native Audio & Roman Urdu |
| **Handwritten Parchi OCR** | ❌ | ⚠️ Generic OCR | ✅ Specialized Kiryana Vision |
| **Khata Credit Risk Awareness** | ❌ Manual | ❌ Blind | ✅ Predictive Risk Scoring |
| **Autonomous Stock Rationing** | ❌ FIFO only | ❌ None | ✅ Priority to good debtors |
| **Replay & Counterfactual Diffs** | ❌ | ❌ | ✅ Live Risk Avoided in PKR |
| **100% Demo Reliability** | N/A | ❌ Network fragile | ✅ Full offline fallback |

---
*Built with ❤️ for Pakistani local enterprises.*
