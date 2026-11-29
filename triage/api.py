"""FastAPI service around the agent.

    POST /triage   {"ticket": "..."}  -> action, reply or handoff details, reasons, timings
    GET  /health                      -> is the model server reachable?
    GET  /metrics                     -> Prometheus metrics

Run: uvicorn triage.api:app --port 8000
"""

import json
import time
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

from . import config, llm
from .graph import triage

app = FastAPI(title="Support Ticket Triage Agent", version="1.0")

TICKETS = Counter("triage_tickets_total", "Tickets processed", ["action", "intent"])
HANDOFF_REASONS = Counter("triage_handoff_reasons_total", "Why tickets went to a human", ["reason"])
DRAFT_PROBLEMS = Counter("triage_draft_problems_total", "Rule violations caught in drafted replies", ["problem"])
LATENCY = Histogram("triage_latency_seconds", "End-to-end latency", buckets=(0.1, 0.5, 1, 2, 5, 10, 20, 40, 80))
STEP_LATENCY = Histogram("triage_step_latency_seconds", "Latency per graph step", ["step"],
                         buckets=(0.001, 0.01, 0.05, 0.1, 0.5, 1, 2, 5, 10, 20, 40))
CONFIDENCE = Histogram("triage_classifier_confidence", "Top intent probability",
                       buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99, 1.0))
SIMILARITY = Histogram("triage_best_similarity", "Similarity to the closest past ticket",
                       buckets=(0.4, 0.5, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0))


class TicketIn(BaseModel):
    ticket: str = Field(..., min_length=1, max_length=5000)


class TriageOut(BaseModel):
    id: str
    action: str
    reply: str | None = None
    handoff: dict | None = None
    intent: str | None = None
    confidence: float | None = None
    reasons: list[str] = []
    timings: dict = {}


@app.get("/health")
def health():
    up = llm.is_up()
    return {"status": "ok" if up else "degraded", "ollama": up, "chat_model": config.CHAT_MODEL}


@app.post("/triage", response_model=TriageOut)
def triage_ticket(body: TicketIn):
    t = time.perf_counter()
    state = triage(body.ticket)
    elapsed = time.perf_counter() - t
    out = TriageOut(
        id=str(uuid.uuid4()),
        action=state["action"],
        reply=state.get("draft") if state["action"] == "auto_reply" else None,
        handoff=state.get("handoff"),
        intent=state.get("intent"),
        confidence=state.get("confidence"),
        reasons=state.get("reasons", []),
        timings=state.get("timings", {}),
    )
    _record(state, out, elapsed)
    return out


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def _record(state, out: TriageOut, elapsed: float):
    TICKETS.labels(out.action, out.intent or "none").inc()
    for r in out.reasons:
        HANDOFF_REASONS.labels(r.split(":")[0]).inc()
    for p in state.get("draft_problems") or []:
        DRAFT_PROBLEMS.labels(p).inc()
    LATENCY.observe(elapsed)
    for step, secs in out.timings.items():
        STEP_LATENCY.labels(step).observe(secs)
    if out.confidence is not None:
        CONFIDENCE.observe(out.confidence)
    if state.get("best_similarity") is not None:
        SIMILARITY.observe(state["best_similarity"])

    # One JSON line per ticket: the audit trail, and the input to scripts/monitor_report.py.
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    row = {
        "ts": datetime.now(timezone.utc).isoformat(), "id": out.id, "action": out.action,
        "intent": out.intent, "confidence": out.confidence, "best_similarity": state.get("best_similarity"),
        "reasons": out.reasons, "draft_problems": state.get("draft_problems"),
        "latency_s": round(elapsed, 3), "ticket_chars": len(state["ticket"]),
    }
    with open(config.LOG_DIR / "decisions.jsonl", "a") as f:
        f.write(json.dumps(row) + "\n")
