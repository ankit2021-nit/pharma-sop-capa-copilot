import os
import json
import uuid
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from agent import search_sop_knowledge_base

app = FastAPI(title="Pharma Shop-Floor SOP & CAPA AI Copilot")

# Vercel serverless functions only allow writes to /tmp
DATA_DIR = Path("/tmp/pharma_copilot_logs") if os.getenv("VERCEL") else Path(__file__).resolve().parent / "logs"
AUDIT_FILE = DATA_DIR / "alcoa_audit_trail.jsonl"
CAPA_FILE = DATA_DIR / "approved_capas.json"
PENDING_DRAFTS: Dict[str, Dict[str, Any]] = {}


def log_alcoa(actor_id: str, role: str, action: str, record_id: str, details: Dict[str, Any]) -> Dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    prev_hash = "GENESIS"
    if AUDIT_FILE.exists():
        lines = AUDIT_FILE.read_text(encoding="utf-8").strip().splitlines()
        if lines:
            prev_hash = hashlib.sha256(lines[-1].encode("utf-8")).hexdigest()

    entry = {
        "audit_id": f"AUD-{uuid.uuid4().hex[:8].upper()}",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "actor_id": actor_id,
        "role": role,
        "action": action,
        "record_id": record_id,
        "details": details,
        "prev_record_sha256": prev_hash,
    }
    entry["record_sha256"] = hashlib.sha256(json.dumps(entry, sort_keys=True).encode("utf-8")).hexdigest()
    with open(AUDIT_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
    return entry


class AlertRequest(BaseModel):
    batch_id: str
    scenario: str


class ApprovalRequest(BaseModel):
    capa_id: str
    approved: bool
    reviewer_id: str
    comments: str


@app.post("/api/analyze")
def analyze_alert(req: AlertRequest):
    sop_context = search_sop_knowledge_base.invoke({"query": req.scenario})
    text_lower = req.scenario.lower()

    if "conductivity" in text_lower or "1.8" in text_lower or "rinse" in text_lower:
        sop_ref = "SOP-MFG-042_Tablet_Press_Cleaning.md"
        severity = "Major"
        containment = "Halt line clearance immediately. Perform a 5-minute Purified Water flush and re-test conductivity."
        capa_plan = "Investigate detergent dosing valve and PW loop quality; verify calibration of inline conductivity sensor."
    elif "pressure" in text_lower or "pa" in text_lower:
        sop_ref = "SOP-MFG-042_Tablet_Press_Cleaning.md"
        severity = "Critical"
        containment = "Halt Rotary Tablet Press RTP-45 immediately, quarantine open product drums, and notify HVAC Maintenance."
        capa_plan = "Inspect HEPA differential pressure transmitter and AHU exhaust damper; perform cross-contamination swab test."
    else:
        sop_ref = "SOP-QA-108_Cleanroom_Excursion.md"
        severity = "Major"
        containment = f"Quarantine exposed in-process Batch {req.batch_id}, pause granulation, and notify QA Lead within 15 minutes."
        capa_plan = f"Inspect AHU chilled water valve and dehumidifier coils; run stability/moisture testing on Batch {req.batch_id}."

    capa_id = f"CAPA-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    draft = {
        "capa_id": capa_id,
        "batch_id": req.batch_id,
        "sop_reference": sop_ref,
        "severity": severity,
        "deviation_summary": req.scenario,
        "immediate_containment": containment,
        "proposed_capa": capa_plan,
        "status": "PENDING_QA_APPROVAL",
    }
    PENDING_DRAFTS[capa_id] = draft
    audit_entry = log_alcoa("AI_COPILOT_AGENT_V1", "Automated Assistant", "CAPA_DRAFT_CREATED", capa_id, draft)
    return {"sop_context": sop_context, "capa_draft": draft, "audit_entry": audit_entry}


@app.post("/api/approve")
def approve_capa(req: ApprovalRequest):
    draft = PENDING_DRAFTS.get(req.capa_id, {"capa_id": req.capa_id, "batch_id": "N/A"})
    status = "APPROVED_AND_COMMITTED" if req.approved else "REJECTED_BY_QA"
    draft["status"] = status
    draft["qa_reviewer_id"] = req.reviewer_id
    draft["qa_comments"] = req.comments
    draft["signed_off_utc"] = datetime.now(timezone.utc).isoformat()

    audit_entry = log_alcoa(
        req.reviewer_id,
        "QA Approver (Human-in-the-Loop)",
        status,
        req.capa_id,
        {"comments": req.comments},
    )

    if req.approved:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        existing: List[Dict[str, Any]] = json.loads(CAPA_FILE.read_text(encoding="utf-8")) if CAPA_FILE.exists() else []
        existing.append(draft)
        CAPA_FILE.write_text(json.dumps(existing, indent=2), encoding="utf-8")

    return {"capa_record": draft, "audit_entry": audit_entry}


@app.get("/", response_class=HTMLResponse)
def home():
    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Pharma SOP & CAPA AI Copilot</title>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 24px; }
    .container { max-width: 920px; margin: 0 auto; }
    .badge { background: #1e293b; border: 1px solid #38bdf8; color: #38bdf8; padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; }
    .card { background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 20px; margin-top: 18px; }
    label { display: block; font-size: 13px; color: #94a3b8; margin-bottom: 6px; font-weight: 600; }
    input, select, textarea { width: 100%; box-sizing: border-box; background: #0f172a; border: 1px solid #475569; color: #f8fafc; padding: 10px; border-radius: 8px; margin-bottom: 14px; font-size: 14px; }
    button { background: #2563eb; color: white; border: none; padding: 10px 18px; border-radius: 8px; font-weight: 600; cursor: pointer; }
    button:hover { background: #1d4ed8; }
    button.approve { background: #16a34a; }
    button.reject { background: #dc2626; margin-left: 8px; }
    pre { background: #020617; border: 1px solid #334155; padding: 14px; border-radius: 8px; overflow-x: auto; font-size: 12.5px; color: #a5f3fc; white-space: pre-wrap; }
    .hidden { display: none; }
  </style>
</head>
<body>
  <div class="container">
    <span class="badge">21 CFR Part 11 &bull; ALCOA+ Governed &bull; LangGraph RAG + HITL</span>
    <h1 style="margin: 10px 0 4px;">Pharma Shop-Floor SOP &amp; CAPA AI Copilot</h1>
    <p style="color:#94a3b8; margin-top:0;">Interactive Proof-of-Concept for Manufacturing Operations &amp; Quality Assurance</p>

    <div class="card">
      <h3>1. Shop-Floor Operator Telemetry / Deviation Alert</h3>
      <label>Batch ID</label>
      <input id="batchId" value="B-2026-089" />
      <label>Select Preset Deviation or Enter Custom Observation</label>
      <select id="preset" onchange="document.getElementById('scenario').value = this.value">
        <option value="Grade C cleanroom temperature spiked to 28.4°C and 64% RH for 40 minutes during granulation.">Cleanroom Temp/RH Excursion (28.4°C, 64% RH, 40 mins)</option>
        <option value="Rotary Tablet Press RTP-45 final rinse conductivity measured 1.85 µS/cm after two Purified Water flushes.">Tablet Press Line Clearance Conductivity Breach (1.85 µS/cm)</option>
        <option value="Compression suite differential pressure dropped to +6 Pa relative to corridor during batch run.">Compression Suite Differential Pressure Drop (+6 Pa)</option>
      </select>
      <textarea id="scenario" rows="3">Grade C cleanroom temperature spiked to 28.4°C and 64% RH for 40 minutes during granulation.</textarea>
      <button onclick="runCopilot()">Run SOP Retrieval &amp; Draft CAPA</button>
    </div>

    <div id="hitlCard" class="card hidden">
      <h3>2. Retrieved SOP Clauses &amp; Human-in-the-Loop (HITL) QA Gate</h3>
      <label>Grounded SOP Citations</label>
      <pre id="sopOutput"></pre>
      <label>AI-Drafted CAPA Record (Paused Pending QA Sign-Off per SOP-QC-019)</label>
      <pre id="capaOutput"></pre>
      <label>QA Reviewer ID</label>
      <input id="reviewerId" value="QA_LEAD_ANKIT_01" />
      <label>QA Review Rationale</label>
      <input id="comments" value="Verified BMS/SCADA trend log and batch quarantine. Approved for QMS commitment." />
      <button class="approve" onclick="submitApproval(true)">Approve &amp; Sign Off (ALCOA+)</button>
      <button class="reject" onclick="submitApproval(false)">Reject Draft</button>
    </div>

    <div id="auditCard" class="card hidden">
      <h3>3. Tamper-Evident ALCOA+ Audit Trail (SHA-256 Hash-Chained)</h3>
      <pre id="auditOutput"></pre>
    </div>
  </div>

  <script>
    let currentCapaId = null;
    async function runCopilot() {
      const res = await fetch('/api/analyze', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          batch_id: document.getElementById('batchId').value,
          scenario: document.getElementById('scenario').value
        })
      });
      const data = await res.json();
      currentCapaId = data.capa_draft.capa_id;
      document.getElementById('sopOutput').textContent = data.sop_context;
      document.getElementById('capaOutput').textContent = JSON.stringify(data.capa_draft, null, 2);
      document.getElementById('auditOutput').textContent = JSON.stringify(data.audit_entry, null, 2);
      document.getElementById('hitlCard').classList.remove('hidden');
      document.getElementById('auditCard').classList.remove('hidden');
    }

    async function submitApproval(approved) {
      const res = await fetch('/api/approve', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          capa_id: currentCapaId,
          approved: approved,
          reviewer_id: document.getElementById('reviewerId').value,
          comments: document.getElementById('comments').value
        })
      });
      const data = await res.json();
      document.getElementById('capaOutput').textContent = JSON.stringify(data.capa_record, null, 2);
      document.getElementById('auditOutput').textContent = JSON.stringify(data.audit_entry, null, 2);
    }
  </script>
</body>
</html>"""


@app.get("/{full_path:path}", response_class=HTMLResponse)
def catch_all(full_path: str):
    return home()