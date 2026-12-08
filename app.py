import os
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from agent import search_sop_knowledge_base

app = FastAPI(title="Shop-Floor SOP & Deviation Assistant")

# Vercel allows writes only in /tmp; locally it saves in ./logs
DATA_DIR = Path("/tmp/shopfloor_logs") if os.getenv("VERCEL") else Path(__file__).resolve().parent / "logs"
TICKETS_FILE = DATA_DIR / "approved_tickets.json"
PENDING_TICKETS: Dict[str, Dict[str, Any]] = {}


class AlertRequest(BaseModel):
    batch_id: str
    issue: str


class ApprovalRequest(BaseModel):
    ticket_id: str
    approved: bool
    supervisor_name: str
    notes: str


@app.post("/api/analyze")
def analyze_issue(req: AlertRequest):
    # 1. Search SOP documents for exact operating rules (RAG)
    sop_reference = search_sop_knowledge_base.invoke({"query": req.issue})
    text = req.issue.lower()

    # 2. Match severity, immediate action, and draft deviation ticket
    if "conductivity" in text or "rinse" in text:
        sop_doc = "SOP-MFG-042_Tablet_Press_Cleaning.md"
        priority = "High"
        immediate_action = "Pause line clearance. Run a 5-minute Purified Water flush and re-check the reading."
        preventive_plan = "Check detergent dosing valve and verify rinse water sensor calibration."
    elif "pressure" in text or "pa" in text:
        sop_doc = "SOP-MFG-042_Tablet_Press_Cleaning.md"
        priority = "Critical"
        immediate_action = "Stop the tablet press immediately, hold open drums, and call HVAC maintenance."
        preventive_plan = "Inspect room airflow dampers and differential pressure sensor."
    else:
        sop_doc = "SOP-QA-108_Cleanroom_Excursion.md"
        priority = "High"
        immediate_action = f"Hold Batch {req.batch_id}, pause granulation, and inform the Shift QA Supervisor."
        preventive_plan = f"Inspect HVAC cooling valve/dehumidifier and check Batch {req.batch_id} quality before release."

    ticket_id = f"DEV-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    draft_ticket = {
        "ticket_id": ticket_id,
        "batch_id": req.batch_id,
        "matched_sop": sop_doc,
        "priority": priority,
        "issue_reported": req.issue,
        "immediate_action": immediate_action,
        "recommended_capa": preventive_plan,
        "status": "WAITING_FOR_SUPERVISOR_APPROVAL",
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }
    PENDING_TICKETS[ticket_id] = draft_ticket
    return {"sop_clauses": sop_reference, "draft_ticket": draft_ticket}


@app.post("/api/approve")
def approve_ticket(req: ApprovalRequest):
    ticket = PENDING_TICKETS.get(req.ticket_id, {"ticket_id": req.ticket_id, "batch_id": "N/A"})
    ticket["status"] = "APPROVED" if req.approved else "REJECTED"
    ticket["approved_by"] = req.supervisor_name
    ticket["supervisor_notes"] = req.notes
    ticket["reviewed_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    if req.approved:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        saved: List[Dict[str, Any]] = json.loads(TICKETS_FILE.read_text(encoding="utf-8")) if TICKETS_FILE.exists() else []
        saved.append(ticket)
        TICKETS_FILE.write_text(json.dumps(saved, indent=2), encoding="utf-8")

    return {"final_ticket": ticket}


@app.get("/", response_class=HTMLResponse)
def home():
    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Shop-Floor SOP & Deviation Assistant</title>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 24px; }
    .container { max-width: 860px; margin: 0 auto; }
    .badge { background: #1e293b; border: 1px solid #38bdf8; color: #38bdf8; padding: 4px 12px; border-radius: 999px; font-size: 12px; font-weight: 600; }
    .card { background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 20px; margin-top: 18px; }
    label { display: block; font-size: 13px; color: #94a3b8; margin-bottom: 6px; font-weight: 600; }
    input, select, textarea { width: 100%; box-sizing: border-box; background: #0f172a; border: 1px solid #475569; color: #f8fafc; padding: 10px; border-radius: 8px; margin-bottom: 14px; font-size: 14px; }
    button { background: #2563eb; color: white; border: none; padding: 10px 18px; border-radius: 8px; font-weight: 600; cursor: pointer; }
    button:hover { background: #1d4ed8; }
    button.approve { background: #16a34a; }
    button.reject { background: #dc2626; margin-left: 8px; }
    pre { background: #020617; border: 1px solid #334155; padding: 14px; border-radius: 8px; overflow-x: auto; font-size: 13px; color: #a5f3fc; white-space: pre-wrap; }
    .hidden { display: none; }
  </style>
</head>
<body>
  <div class="container">
    <span class="badge">AI SOP Search (RAG) &bull; Automated Ticket Drafting &bull; Human Approval</span>
    <h1 style="margin: 10px 0 4px;">Shop-Floor SOP &amp; Deviation Assistant</h1>
    <p style="color:#94a3b8; margin-top:0;">Instant SOP troubleshooting and deviation ticket workflow for manufacturing teams</p>

    <div class="card">
      <h3>Step 1: Report Shop-Floor Issue</h3>
      <label>Batch ID</label>
      <input id="batchId" value="B-2026-089" />
      <label>Choose Sample Issue or Type Your Own</label>
      <select id="preset" onchange="document.getElementById('issue').value = this.value">
        <option value="Cleanroom temperature reached 28.4°C and 64% RH for 40 minutes during granulation.">Cleanroom Temp &amp; Humidity Spike (28.4°C, 64% RH)</option>
        <option value="Tablet press final rinse water conductivity measured 1.85 µS/cm after cleaning.">Tablet Press Rinse Conductivity High (1.85 µS/cm)</option>
        <option value="Compression room differential pressure dropped to +6 Pa during batch run.">Compression Room Pressure Drop (+6 Pa)</option>
      </select>
      <textarea id="issue" rows="3">Cleanroom temperature reached 28.4°C and 64% RH for 40 minutes during granulation.</textarea>
      <button onclick="checkSop()">Find SOP &amp; Draft Ticket</button>
    </div>

    <div id="reviewCard" class="card hidden">
      <h3>Step 2: Matched SOP Rule &amp; Supervisor Approval</h3>
      <label>Relevant SOP Section Found</label>
      <pre id="sopBox"></pre>
      <label>Draft Deviation / CAPA Ticket (Requires Human Sign-Off)</label>
      <pre id="ticketBox"></pre>
      <label>Supervisor Name / ID</label>
      <input id="supervisorName" value="Ankit Prasad (Shift QA)" />
      <label>Approval Note</label>
      <input id="notes" value="Verified machine logs and batch hold. Approved." />
      <button class="approve" onclick="reviewTicket(true)">Approve Ticket</button>
      <button class="reject" onclick="reviewTicket(false)">Reject Ticket</button>
    </div>
  </div>

  <script>
    let currentTicketId = null;
    async function checkSop() {
      const res = await fetch('/api/analyze', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          batch_id: document.getElementById('batchId').value,
          issue: document.getElementById('issue').value
        })
      });
      const data = await res.json();
      currentTicketId = data.draft_ticket.ticket_id;
      document.getElementById('sopBox').textContent = data.sop_clauses;
      document.getElementById('ticketBox').textContent = JSON.stringify(data.draft_ticket, null, 2);
      document.getElementById('reviewCard').classList.remove('hidden');
    }

    async function reviewTicket(approved) {
      const res = await fetch('/api/approve', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          ticket_id: currentTicketId,
          approved: approved,
          supervisor_name: document.getElementById('supervisorName').value,
          notes: document.getElementById('notes').value
        })
      });
      const data = await res.json();
      document.getElementById('ticketBox').textContent = JSON.stringify(data.final_ticket, null, 2);
    }
  </script>
</body>
</html>"""


@app.get("/{full_path:path}", response_class=HTMLResponse)
def catch_all(full_path: str):
    return home()