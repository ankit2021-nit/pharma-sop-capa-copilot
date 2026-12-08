"""
Pharma Shop-Floor SOP & CAPA AI Copilot
---------------------------------------
Demonstrates:
1. Retrieval-Augmented Generation (RAG) with source citations over Pharma SOPs.
2. Agentic Tool Calling (SOP lookup + CAPA ticket drafting) via LangGraph.
3. Human-in-the-Loop (HITL) QA approval checkpoint via LangGraph `interrupt()`.
4. Immutable ALCOA+ compliant audit logging (21 CFR Part 11 aligned).
"""

import os
import re
import json
import uuid
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import TypedDict, Annotated, List, Dict, Any, Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, AIMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt, Command

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
SOP_DIR = BASE_DIR / "sops"
LOG_DIR = BASE_DIR / "logs"
AUDIT_LOG_FILE = LOG_DIR / "alcoa_audit_trail.jsonl"
CAPA_DB_FILE = LOG_DIR / "approved_capas.json"


# ---------------------------------------------------------------------------
# 1. ALCOA+ Audit Trail Utility (21 CFR Part 11 Aligned)
# ---------------------------------------------------------------------------
def append_alcoa_audit_log(
    actor_id: str,
    role: str,
    action: str,
    record_id: str,
    details: Dict[str, Any],
) -> Dict[str, Any]:
    """Appends a tamper-evident, timestamped audit entry to an append-only JSONL log."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    utc_now = datetime.now(timezone.utc).isoformat()

    prev_hash = "GENESIS"
    if AUDIT_LOG_FILE.exists():
        lines = AUDIT_LOG_FILE.read_text(encoding="utf-8").strip().splitlines()
        if lines:
            prev_hash = hashlib.sha256(lines[-1].encode("utf-8")).hexdigest()

    entry = {
        "audit_id": f"AUD-{uuid.uuid4().hex[:8].upper()}",
        "timestamp_utc": utc_now,
        "actor_id": actor_id,
        "role": role,
        "action": action,
        "record_id": record_id,
        "details": details,
        "prev_record_sha256": prev_hash,
    }
    serialized = json.dumps(entry, sort_keys=True)
    entry["record_sha256"] = hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    with open(AUDIT_LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
    return entry


# ---------------------------------------------------------------------------
# 2. Lightweight Deterministic SOP Retriever (Zero-Dependency RAG)
# ---------------------------------------------------------------------------
def load_sop_chunks() -> List[Dict[str, str]]:
    chunks = []
    for path in sorted(SOP_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        sections = re.split(r"(?=^## )", text, flags=re.MULTILINE)
        for sec in sections:
            sec = sec.strip()
            if sec:
                chunks.append({"source": path.name, "content": sec})
    return chunks


SOP_CHUNKS = load_sop_chunks()


@tool
def search_sop_knowledge_base(query: str) -> str:
    """
    Search validated pharmaceutical SOP documents for operating limits,
    line clearance rules, cleanroom excursion thresholds, and CAPA triggers.
    Always cite the exact SOP filename returned.
    """
    tokens = set(re.findall(r"[a-z0-9]+", query.lower()))
    scored = []
    for chunk in SOP_CHUNKS:
        chunk_tokens = set(re.findall(r"[a-z0-9]+", chunk["content"].lower()))
        overlap = len(tokens & chunk_tokens)
        if overlap > 0:
            scored.append((overlap, chunk))

    scored.sort(key=lambda x: x[0], reverse=True)
    top_hits = [c for _, c in scored[:3]] or SOP_CHUNKS[:2]

    formatted = []
    for hit in top_hits:
        formatted.append(f"[SOURCE: {hit['source']}]\n{hit['content']}")
    return "\n\n---\n\n".join(formatted)


class CapaDraftInput(BaseModel):
    batch_id: str = Field(..., description="Affected manufacturing batch ID, e.g., B-2026-089")
    sop_reference: str = Field(..., description="Cited SOP document ID, e.g., SOP-QA-108")
    severity: str = Field(..., description="Minor, Major, or Critical")
    deviation_summary: str = Field(..., description="Clear factual description of the shop-floor deviation")
    immediate_containment: str = Field(..., description="Immediate containment action per SOP")
    proposed_capa: str = Field(..., description="Corrective and preventive action plan")


@tool(args_schema=CapaDraftInput)
def submit_capa_for_qa_approval(
    batch_id: str,
    sop_reference: str,
    severity: str,
    deviation_summary: str,
    immediate_containment: str,
    proposed_capa: str,
) -> str:
    """
    Drafts a CAPA record and pauses execution for mandatory Human-in-the-Loop (QA Reviewer)
    approval before committing to the QMS database (21 CFR Part 11 / ALCOA+ compliance).
    """
    capa_id = f"CAPA-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    draft_payload = {
        "capa_id": capa_id,
        "batch_id": batch_id,
        "sop_reference": sop_reference,
        "severity": severity,
        "deviation_summary": deviation_summary,
        "immediate_containment": immediate_containment,
        "proposed_capa": proposed_capa,
        "status": "PENDING_QA_APPROVAL",
    }

    append_alcoa_audit_log(
        actor_id="AI_COPILOT_AGENT_V1",
        role="Automated Assistant",
        action="CAPA_DRAFT_CREATED",
        record_id=capa_id,
        details=draft_payload,
    )

    # Human-in-the-Loop (HITL) Interrupt Gate
    qa_decision = interrupt(
        {
            "message": "QA REVIEW REQUIRED: Please approve or reject this CAPA draft.",
            "capa_draft": draft_payload,
        }
    )

    approved = bool(qa_decision.get("approved", False))
    reviewer_id = qa_decision.get("reviewer_id", "UNKNOWN_QA")
    comments = qa_decision.get("comments", "")

    final_status = "APPROVED_AND_COMMITTED" if approved else "REJECTED_BY_QA"
    draft_payload["status"] = final_status
    draft_payload["qa_reviewer_id"] = reviewer_id
    draft_payload["qa_comments"] = comments
    draft_payload["signed_off_utc"] = datetime.now(timezone.utc).isoformat()

    append_alcoa_audit_log(
        actor_id=reviewer_id,
        role="QA Approver (Human-in-the-Loop)",
        action=final_status,
        record_id=capa_id,
        details={"comments": comments, "batch_id": batch_id},
    )

    if approved:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        existing = json.loads(CAPA_DB_FILE.read_text(encoding="utf-8")) if CAPA_DB_FILE.exists() else []
        existing.append(draft_payload)
        CAPA_DB_FILE.write_text(json.dumps(existing, indent=2), encoding="utf-8")
        return f"SUCCESS: {capa_id} approved by {reviewer_id} and committed to QMS."

    return f"REJECTED: {capa_id} was rejected by {reviewer_id}. Reason: {comments}"


# ---------------------------------------------------------------------------
# 3. LangGraph Agent Orchestration
# ---------------------------------------------------------------------------
class AgentState(TypedDict):
    messages: Annotated[List[BaseMessage], add_messages]


SYSTEM_PROMPT = """You are the Zydus Manufacturing Shop-Floor SOP & CAPA Copilot.
Your role is to assist manufacturing operators and QA engineers with SOP guidance, deviation triage, and CAPA drafting.

STRICT GOVERNANCE RULES:
1. Always call `search_sop_knowledge_base` first before answering any operational limit, cleaning, or excursion question.
2. Always cite the exact SOP filename (e.g., `SOP-QA-108_Cleanroom_Excursion.md`) in your answer for explainability.
3. If an event breaches a Major or Critical SOP threshold, explain the required immediate containment and invoke `submit_capa_for_qa_approval` so a human QA reviewer can sign off.
4. Never fabricate SOP numbers or limits not present in the retrieved documents.
"""


def build_copilot_graph():
    tools = [search_sop_knowledge_base, submit_capa_for_qa_approval]
    tools_by_name = {t.name: t for t in tools}

    model_name = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    llm = ChatOpenAI(model=model_name, temperature=0).bind_tools(tools)

    def agent_node(state: AgentState):
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]
        response = llm.invoke(messages)
        return {"messages": [response]}

    def tool_node(state: AgentState):
        last_msg = state["messages"][-1]
        outputs = []
        for tool_call in last_msg.tool_calls:
            selected_tool = tools_by_name[tool_call["name"]]
            result = selected_tool.invoke(tool_call["args"])
            outputs.append(
                ToolMessage(
                    content=str(result),
                    name=tool_call["name"],
                    tool_call_id=tool_call["id"],
                )
            )
        return {"messages": outputs}

    def should_continue(state: AgentState):
        last_msg = state["messages"][-1]
        if getattr(last_msg, "tool_calls", None):
            return "tools"
        return END

    workflow = StateGraph(AgentState)
    workflow.add_node("agent", agent_node)
    workflow.add_node("tools", tool_node)

    workflow.add_edge(START, "agent")
    workflow.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
    workflow.add_edge("tools", "agent")

    return workflow.compile(checkpointer=MemorySaver())


# ---------------------------------------------------------------------------
# 4. Interactive CLI Demo (Works with OpenAI API Key OR Offline Simulation)
# ---------------------------------------------------------------------------
def run_offline_simulation():
    """Runs a deterministic end-to-end demo if OPENAI_API_KEY is not configured."""
    print("\n[INFO] OPENAI_API_KEY not found — running Offline Governance Simulation Mode.\n")
    query = (
        "Operator Alert: Cleanroom Grade C temperature reached 28.4°C and 64% RH for 40 minutes "
        "during Batch B-2026-089 granulation. Check SOP and initiate CAPA if required."
    )
    print(f"Operator Query:\n  {query}\n")

    sop_context = search_sop_knowledge_base.invoke({"query": "cleanroom temperature 28.4 RH excursion"})
    print("Step 1 — Retrieved Validated SOP Context:")
    print(sop_context)
    print("\n" + "=" * 70 + "\n")

    capa_id = f"CAPA-{datetime.now(timezone.utc).strftime('%Y%m%d')}-DEMO"
    draft = {
        "capa_id": capa_id,
        "batch_id": "B-2026-089",
        "sop_reference": "SOP-QA-108_Cleanroom_Excursion.md",
        "severity": "Major",
        "deviation_summary": "Grade C cleanroom temperature reached 28.4°C (>27.0°C limit) and 64% RH (>60% limit) for 40 minutes during granulation.",
        "immediate_containment": "Quarantine exposed in-process Batch B-2026-089, pause granulation immediately, and notify QA Lead within 15 minutes.",
        "proposed_capa": "Inspect AHU chilled water valve and dehumidifier coils; perform stability/moisture impact testing on Batch B-2026-089 prior to release.",
        "status": "PENDING_QA_APPROVAL",
    }

    append_alcoa_audit_log("AI_COPILOT_AGENT_V1", "Automated Assistant", "CAPA_DRAFT_CREATED", capa_id, draft)
    print("Step 2 — AI Agent Drafted CAPA & Paused at Human-in-the-Loop Gate:")
    print(json.dumps(draft, indent=2))

    # Simulate QA Human Sign-off
    reviewer = "QA_LEAD_ANKIT_01"
    decision_note = "Verified BMS trend log. Containment confirmed; approved CAPA initiation."
    draft["status"] = "APPROVED_AND_COMMITTED"
    draft["qa_reviewer_id"] = reviewer
    draft["qa_comments"] = decision_note
    draft["signed_off_utc"] = datetime.now(timezone.utc).isoformat()

    append_alcoa_audit_log(reviewer, "QA Approver (Human-in-the-Loop)", "APPROVED_AND_COMMITTED", capa_id, {"comments": decision_note})
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    CAPA_DB_FILE.write_text(json.dumps([draft], indent=2), encoding="utf-8")

    print(f"\nStep 3 — QA Sign-Off Recorded ({reviewer}).")
    print(f"  -> Approved CAPA saved to: {CAPA_DB_FILE}")
    print(f"  -> Tamper-evident ALCOA+ audit log saved to: {AUDIT_LOG_FILE}")


def main():
    if not os.getenv("OPENAI_API_KEY"):
        run_offline_simulation()
        return

    graph = build_copilot_graph()
    config = {"configurable": {"thread_id": "shopfloor-session-001"}}

    user_prompt = (
        "Cleanroom Grade C temperature spiked to 28.4°C and 64% RH for 40 minutes during Batch B-2026-089 "
        "granulation. What does our SOP require, and please initiate a CAPA if needed."
    )
    print(f"\n[Operator]: {user_prompt}\n")

    # Run until LangGraph hits the Human-in-the-Loop interrupt()
    for event in graph.stream({"messages": [HumanMessage(content=user_prompt)]}, config=config):
        if "__interrupt__" in event:
            intr_payload = event["__interrupt__"][0].value
            print("\n[HITL GATE PAUSED] Pending QA Approval:")
            print(json.dumps(intr_payload["capa_draft"], indent=2))

            approval = input("\nApprove CAPA? (y/n): ").strip().lower() == "y"
            reviewer_id = input("Enter QA Reviewer ID (e.g., QA_MGR_04): ").strip() or "QA_MGR_04"
            comments = input("Enter QA Review Rationale: ").strip() or "Verified BMS excursion log and containment."

            # Resume graph execution with human sign-off
            for resumed_event in graph.stream(
                Command(resume={"approved": approval, "reviewer_id": reviewer_id, "comments": comments}),
                config=config,
            ):
                if "agent" in resumed_event:
                    print("\n[Copilot Final Response]:")
                    print(resumed_event["agent"]["messages"][-1].content)


if __name__ == "__main__":
    main()
