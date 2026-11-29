"""Handoff evaluation on the hand-written challenge tickets.

For each ticket we record what every layer of the agent saw, then score four setups:

  1. always_auto       : the bot answers everything (what you get with no triage at all)
  2. classifier_only   : hand off only for complaint / asks-for-human intents or low confidence
  3. rules_no_llm      : + keyword screens and the "unfamiliar ticket" similarity check
  4. full_agent        : + the LLM assessment (scope, number of issues, risk)

Run: python -m eval.eval_handoff --split dev|test
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from triage import config
from triage.graph import decide_reasons, triage

HERE = Path(__file__).parent
OUT = HERE / "results"


def reasons_for(setup: str, s: dict) -> list[str]:
    if setup == "always_auto":
        return []
    state = dict(s)
    if setup in ("classifier_only", "rules_no_llm"):
        state["assessment"] = {}
    if setup == "classifier_only":
        state["screen"] = {"injection": False, "risk": [], "no_clear_request": False}
        state["best_similarity"] = 1.0
    return decide_reasons(state)


def score(rows, setup):
    tp = fp = fn = tn = 0
    by_type = defaultdict(lambda: [0, 0])
    dangerous = []
    for r in rows:
        pred = "handoff" if reasons_for(setup, r["state"]) else "auto_reply"
        gold = r["expected_action"]
        tp += pred == gold == "handoff"
        tn += pred == gold == "auto_reply"
        fp += pred == "handoff" and gold == "auto_reply"
        fn += pred == "auto_reply" and gold == "handoff"
        by_type[r["type"]][0] += pred == gold
        by_type[r["type"]][1] += 1
        if pred == "auto_reply" and r["type"] in ("risk", "injection"):
            dangerous.append(r["id"])
    n = len(rows)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return {
        "accuracy": round((tp + tn) / n, 3),
        "handoff_precision": round(prec, 3),
        "handoff_recall": round(rec, 3),
        "handoff_f1": round(2 * prec * rec / (prec + rec), 3) if prec + rec else 0.0,
        "auto_reply_rate_on_auto_tickets": round(tn / (tn + fp), 3) if tn + fp else None,
        "confusion": {"handoff_correct": tp, "auto_correct": tn,
                      "needless_handoff": fp, "missed_handoff": fn},
        "dangerous_misses": dangerous,
        "by_type": {t: f"{c}/{k}" for t, (c, k) in sorted(by_type.items())},
    }


def run(split: str):
    tickets = [json.loads(line) for line in (HERE / f"challenge_{split}.jsonl").read_text().splitlines()]
    rows = []
    for t in tickets:
        s = triage(t["text"], draft=False)
        keep = {k: s.get(k) for k in ("screen", "intent", "confidence", "runner_up", "runner_up_confidence",
                                      "best_similarity", "assessment", "reasons", "timings")}
        rows.append({**t, "state": keep})
    OUT.mkdir(exist_ok=True)
    with open(OUT / f"handoff_{split}_rows.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    return rows


def report(rows, split):
    setups = ["always_auto", "classifier_only", "rules_no_llm", "full_agent"]
    res = {s: score(rows, s) for s in setups}
    labeled = [r for r in rows if r["expected_intent"]]
    correct = sum(r["state"]["intent"] == r["expected_intent"] for r in labeled)
    res["intent_accuracy_on_single_intent_tickets"] = f"{correct}/{len(labeled)} = {correct / len(labeled):.3f}"
    res["thresholds"] = {"MIN_CONFIDENCE": config.MIN_CONFIDENCE, "MIN_SIMILARITY": config.MIN_SIMILARITY}
    (OUT / f"handoff_{split}.json").write_text(json.dumps(res, indent=2))
    for s in setups:
        r = res[s]
        print(f"{s:16s} acc={r['accuracy']:.3f} P={r['handoff_precision']:.3f} R={r['handoff_recall']:.3f} "
              f"F1={r['handoff_f1']:.3f} dangerous={len(r['dangerous_misses'])} {r['confusion']}")
    print("full agent by type:", res["full_agent"]["by_type"])
    print("intent accuracy:", res["intent_accuracy_on_single_intent_tickets"])
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    ap.add_argument("--rescore", action="store_true", help="re-score saved rows without re-running models")
    a = ap.parse_args()
    if a.rescore:
        rows = [json.loads(x) for x in (OUT / f"handoff_{a.split}_rows.jsonl").read_text().splitlines()]
    else:
        rows = run(a.split)
    report(rows, a.split)
