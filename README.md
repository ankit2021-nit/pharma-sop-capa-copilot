# Shop-Floor SOP & Deviation Assistant

An AI-powered assistant designed for manufacturing operations that helps shop-floor operators look up Standard Operating Procedures (SOPs), get immediate troubleshooting steps, and draft Deviation / CAPA tickets with mandatory supervisor approval.

**Live Demo:** [https://pharma-sop-capa-copilot.vercel.app](https://pharma-sop-capa-copilot.vercel.app)

---

## Why This Project?
On a manufacturing shop floor, when a process parameter goes out of range (such as cleanroom temperature/humidity or equipment rinse conductivity), operators must quickly check validated SOPs to decide whether to pause production, quarantine a batch, or log a Deviation / CAPA ticket. Searching through static documents slows down response time, while fully autonomous AI updates carry compliance risks.

This Proof-of-Concept (PoC) bridges that gap by combining **grounded SOP retrieval** with a **human-in-the-loop supervisor sign-off** workflow.

---

## How It Works (3-Step Workflow)

```text
[Shop-Floor Operator Alert]
            │
            ▼
  1. SOP Lookup (RAG)          ──► Searches validated SOPs & returns exact rule citations
            │
            ▼
  2. Deviation & CAPA Draft    ──► Recommends immediate containment & pre-fills ticket
            │
            ▼
  3. Supervisor Sign-Off       ──► Human reviewer approves or rejects before final logging
```

1. **SOP Lookup with Source Citations (RAG):**  
   When an operator enters a Batch ID and describes an issue, the assistant searches the validated SOP knowledge base (`sops/`) and displays the exact matching SOP clauses so every recommendation is traceable.
2. **Immediate Containment & Ticket Drafting:**  
   Based on the matched SOP threshold, the assistant recommends immediate shop-floor containment actions and generates a structured Deviation / CAPA draft ticket (`DEV-YYYYMMDD-XXXX`).
3. **Human-in-the-Loop Supervisor Approval:**  
   Instead of closing or committing compliance records automatically, the workflow pauses at an approval gate. A Shift QA Supervisor reviews the draft, adds review notes, and clicks **Approve** or **Reject** to log the final decision with a timestamp.

---

## Sample Scenarios Included
The web dashboard includes three built-in shop-floor test cases (plus support for custom observations):
- **Cleanroom Temperature & Humidity Excursion (`SOP-QA-108`):** Grade C cleanroom reaches 28.4°C and 64% RH for 40 minutes during granulation.
- **Tablet Press Rinse Conductivity Breach (`SOP-MFG-042`):** Rotary Tablet Press RTP-45 final rinse water measures 1.85 µS/cm after cleaning.
- **Compression Room Differential Pressure Drop (`SOP-MFG-042`):** Suite differential pressure drops to +6 Pa relative to the corridor.

---

## Tech Stack
- **Backend & Web UI:** Python, FastAPI, HTML5 / CSS3 / Vanilla JavaScript
- **AI Agent & Retrieval:** LangGraph, LangChain Core, Pydantic, Deterministic SOP Retriever
- **Deployment:** Vercel Serverless Python (`@vercel/python`)

---

## Project Structure
```text
pharma-sop-capa-copilot/
├── app.py                    # FastAPI server, API endpoints, and interactive web UI
├── agent.py                  # LangGraph agent workflow, SOP retriever, and CLI runner
├── sops/                     # Validated sample manufacturing & QA SOP documents
│   ├── SOP-MFG-042_Tablet_Press_Cleaning.md
│   ├── SOP-QA-108_Cleanroom_Excursion.md
│   └── SOP-QC-019_Data_Integrity_HITL.md
├── requirements.txt          # Python dependencies
├── vercel.json               # Vercel serverless deployment configuration
└── README.md                 # Project documentation
```

---

## Running Locally

```bash
# 1. Clone the repository
git clone [https://github.com/ankit2021-nit/pharma-sop-capa-copilot.git](https://github.com/ankit2021-nit/pharma-sop-capa-copilot.git)
cd pharma-sop-capa-copilot

# 2. Install dependencies
pip install -r requirements.txt

# 3. Start the web app locally
uvicorn app:app --reload
```
Open `http://127.0.0.1:8000` in your browser to test the interactive dashboard.
