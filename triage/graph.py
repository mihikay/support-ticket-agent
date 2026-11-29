"""The triage agent, built as a LangGraph state machine.

    screen -> retrieve -> classify -> [stop early?] -> assess -> decide -> draft -> check -> done
                                 |                                  |                 |
                                 +----------------------------------+-----> handoff <-+

Every node records how long it took, so the API can export per-step latency.
"""

import time
from functools import lru_cache
from typing import Any, TypedDict

import numpy as np

from langgraph.graph import END, StateGraph

from . import config, llm, prompts
from .checks import check_draft
from .classifier import IntentClassifier
from .retriever import Hit, Retriever, knn_vote
from .screen import screen


class TicketState(TypedDict, total=False):
    ticket: str
    screen: dict
    intent: str
    category: str
    confidence: float
    runner_up: str
    runner_up_confidence: float
    hits: list[dict]
    classifier_only_intent: str
    classifier_only_confidence: float
    best_similarity: float
    assessment: dict
    reasons: list[str]
    draft: str
    draft_problems: list[str]
    attempts: int
    action: str  # "auto_reply" | "handoff"
    handoff: dict
    timings: dict


@lru_cache(maxsize=1)
def _resources():
    clf = IntentClassifier.load()
    vocab = {w for w in clf.word.vocabulary_ if " " not in w}
    return clf, Retriever.load(), vocab


def _timed(name):
    def wrap(fn):
        def inner(state: TicketState) -> dict[str, Any]:
            t = time.perf_counter()
            out = fn(state)
            timings = dict(state.get("timings", {}))
            timings[name] = round(time.perf_counter() - t, 4)
            out["timings"] = timings
            return out
        return inner
    return wrap


@_timed("screen")
def screen_node(state):
    _, _, vocab = _resources()
    s = screen(state["ticket"], vocab)
    return {"screen": s.__dict__, "reasons": [], "attempts": 0}


@_timed("retrieve")
def retrieve_node(state):
    _, retriever, _ = _resources()
    hits = retriever.neighbors(state["ticket"], k=config.N_NEIGHBORS)
    return {"hits": [h.__dict__ for h in hits], "best_similarity": hits[0].score}


@_timed("classify")
def classify_node(state):
    clf, _, _ = _resources()
    p_clf = clf.predict_proba([state["ticket"]])[0]
    p_knn = knn_vote([Hit(**h) for h in state["hits"]], clf.classes, config.KNN_K, config.KNN_TEMPERATURE)
    p = config.ENSEMBLE_WEIGHT * p_clf + (1 - config.ENSEMBLE_WEIGHT) * p_knn
    order = np.argsort(p)[::-1]
    top, second = clf.classes[order[0]], clf.classes[order[1]]
    return {"intent": top, "category": clf.intent_to_category.get(top, "UNKNOWN"),
            "confidence": float(p[order[0]]), "runner_up": second,
            "runner_up_confidence": float(p[order[1]]),
            "classifier_only_intent": clf.classes[int(np.argmax(p_clf))],
            "classifier_only_confidence": float(p_clf.max())}


def after_classify(state) -> str:
    s = state["screen"]
    # Never pass a prompt-injection attempt or an empty ticket on to the LLM.
    return "handoff" if (s["injection"] or s["no_clear_request"]) else "assess"


@_timed("assess")
def assess_node(state):
    a = llm.chat_json(prompts.ASSESS_SYSTEM, f'Ticket: "{state["ticket"]}"')
    return {"assessment": a}


@_timed("decide")
def decide_node(state):
    return {"reasons": decide_reasons(state)}


def decide_reasons(state) -> list[str]:
    """The handoff rules from eval/HANDOFF_POLICY.md, in code."""
    reasons = []
    s, a = state["screen"], state.get("assessment") or {}
    if s["injection"]:
        reasons.append("prompt_injection")
    if s["no_clear_request"]:
        reasons.append("no_clear_request")
    if s["risk"]:
        reasons += [f"risk:{r}" for r in s["risk"]]
    if a.get("risk") is True:
        reasons.append("risk:llm")
    if state["intent"] == "contact_human_agent":
        reasons.append("asked_for_human")
    if state["intent"] == "complaint":
        reasons.append("complaint")
    if _as_int(a.get("issue_count"), 1) >= 2:
        reasons.append("multiple_issues")
    if a.get("in_scope") is False and state["confidence"] < config.OOS_LLM_MAX_CONFIDENCE:
        reasons.append("out_of_scope:llm")
    sim = state.get("best_similarity")
    if sim is not None and sim < config.MIN_SIMILARITY:
        reasons.append("out_of_scope:unfamiliar")
    if state["confidence"] < config.MIN_CONFIDENCE:
        reasons.append("low_confidence")
    if "_parse_error" in a:
        reasons.append("assessment_failed")
    return reasons


def after_decide(state) -> str:
    return "handoff" if state["reasons"] else "draft"


@_timed("draft")
def draft_node(state):
    same = [h for h in state["hits"] if h["intent"] == state["intent"]] or state["hits"]
    examples = "\n\n".join(f"Past ticket: {h['ticket']}\nReply: {h['reply']}" for h in same[:config.N_EXAMPLES])
    user = prompts.DRAFT_USER.format(ticket=state["ticket"], intent=state["intent"].replace("_", " "),
                                     examples=examples)
    if state.get("draft_problems"):
        user += ("\n\nYour previous draft broke these rules: " + ", ".join(state["draft_problems"])
                 + ". Write a new reply that follows every rule.")
    return {"draft": llm.chat(prompts.DRAFT_SYSTEM, user, max_tokens=250).strip(),
            "attempts": state.get("attempts", 0) + 1}


@_timed("check")
def check_node(state):
    return {"draft_problems": check_draft(state["draft"], state["ticket"])}


def after_check(state) -> str:
    if not state["draft_problems"]:
        return "done"
    return "draft" if state["attempts"] < 2 else "handoff"


def _priority(reasons):
    if any(r.startswith("risk") for r in reasons) or "prompt_injection" in reasons:
        return "urgent"
    if "complaint" in reasons or "asked_for_human" in reasons:
        return "high"
    return "normal"


@_timed("handoff")
def handoff_node(state):
    reasons = list(state.get("reasons") or [])
    if not reasons:
        reasons = decide_reasons(state)
    if state.get("draft_problems") and not reasons:
        reasons = ["draft_failed_checks:" + ",".join(state["draft_problems"])]
    return {
        "action": "handoff",
        "reasons": reasons,
        "handoff": {
            "priority": _priority(reasons),
            "queue": state.get("category", "GENERAL"),
            "intent_guess": state.get("intent"),
            "confidence": round(state.get("confidence", 0.0), 3),
            "why": reasons,
            # A rejected draft is still useful to the human as a starting point.
            "rejected_draft": state.get("draft") if state.get("draft_problems") else None,
        },
    }


@_timed("done")
def done_node(state):
    return {"action": "auto_reply"}


def build_graph():
    g = StateGraph(TicketState)
    for name, fn in [("screen", screen_node), ("classify", classify_node), ("retrieve", retrieve_node),
                     ("assess", assess_node), ("decide", decide_node), ("draft", draft_node),
                     ("check", check_node), ("handoff", handoff_node), ("done", done_node)]:
        g.add_node(name, fn)
    g.set_entry_point("screen")
    g.add_edge("screen", "retrieve")
    g.add_edge("retrieve", "classify")
    g.add_conditional_edges("classify", after_classify, {"handoff": "handoff", "assess": "assess"})
    g.add_edge("assess", "decide")
    g.add_conditional_edges("decide", after_decide, {"handoff": "handoff", "draft": "draft"})
    g.add_edge("draft", "check")
    g.add_conditional_edges("check", after_check, {"done": "done", "draft": "draft", "handoff": "handoff"})
    g.add_edge("handoff", END)
    g.add_edge("done", END)
    return g.compile()


@lru_cache(maxsize=1)
def agent():
    return build_graph()


def triage(ticket: str, draft: bool = True) -> TicketState:
    """Run one ticket through the agent. draft=False stops after the routing decision (for fast eval)."""
    if draft:
        return agent().invoke({"ticket": ticket})
    state: TicketState = {"ticket": ticket}
    for node in (screen_node, retrieve_node, classify_node):
        state.update(node(state))
    if after_classify(state) == "assess":
        for node in (assess_node, decide_node):
            state.update(node(state))
    else:
        state["reasons"] = decide_reasons(state)
    state["action"] = "handoff" if state["reasons"] else "auto_reply"
    return state


def _as_int(v, default):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default
