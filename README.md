# Pharma Shop-Floor SOP & CAPA AI Copilot

An agentic AI Proof-of-Concept (PoC) designed for pharmaceutical manufacturing operations. It assists shop-floor operators and Quality Assurance (QA) engineers with real-time Standard Operating Procedure (SOP) guidance, deviation severity triage, automated CAPA drafting, and **Human-in-the-Loop (HITL)** electronic sign-off aligned with **21 CFR Part 11** and **ALCOA+** data integrity principles.

## Architecture & Governance Flow

```
[Shop-Floor Operator Alert]
           │
           ▼
┌─────────────────────────────────────────┐
│   LangGraph Orchestrator (StateGraph)   │
│  1. Tool Call: search_sop_knowledge_base│ ──► Retrieves SOP clauses + exact source citations
│  2. Reasoning: Evaluate Threshold Breach│ ──► Checks Minor vs. Major/Critical limits
│  3. Tool Call: submit_capa_for_qa_...   │ ──► Generates structured CAPA JSON payload
└─────────────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────┐
│  Human-in-the-Loop (HITL) Interrupt Gate│ ──► Execution pauses via LangGraph `interrupt()`
│  (Mandatory QA Reviewer Sign-Off)       │     No autonomous QMS write allowed per SOP-QC-019
└─────────────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────┐
│   ALCOA+ Tamper-Evident Audit Trail     │ ──► Append-only SHA-256 hash-chained JSONL log
│   & QMS CAPA Repository                 │     (Attributable, Contemporaneous, Enduring)
└─────────────────────────────────────────┘
```

## Key Features
- **Grounded SOP Retrieval with Citations:** Searches validated manufacturing, cleanroom, and QC SOP documents (`sops/`) and enforces source citations for explainability.
- **Automated Deviation Triage & CAPA Drafting:** Evaluates telemetry/excursion readings (e.g., cleanroom temperature/RH spikes, tablet press rinse conductivity) against SOP limits and drafts structured CAPA records.
- **Human-in-the-Loop (HITL) Governance:** Uses LangGraph's `interrupt()` and `Command(resume=...)` checkpointing so an AI agent can prepare compliance documentation while requiring human QA approval before committing to QMS.
- **ALCOA+ Audit Trail (`logs/alcoa_audit_trail.jsonl`):** Records every AI draft creation and human sign-off with UTC timestamps, actor IDs, and SHA-256 hash chaining.

## Quickstart

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure API key (Optional — runs an offline governance demo if omitted)
cp .env.example .env

# 3. Run the Copilot
python agent.py
```

## Project Structure
```text
pharma-sop-capa-copilot/
├── agent.py                  # LangGraph agent, SOP retriever, HITL gate, ALCOA+ logger
├── requirements.txt          # Python dependencies
├── .env.example              # Environment variable template
├── README.md                 # Architecture & setup documentation
└── sops/                     # Validated mock pharmaceutical SOPs
    ├── SOP-MFG-042_Tablet_Press_Cleaning.md
    ├── SOP-QA-108_Cleanroom_Excursion.md
    └── SOP-QC-019_Data_Integrity_HITL.md
```
"# pharma-sop-capa-copilot" 
