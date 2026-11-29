"""Summarize the decision log the API writes, and flag drift.

Compares the most recent tickets against the earlier ones: handoff rate, average classifier
confidence, average similarity to past tickets, and the share of drafts the checks rejected.
A big move in any of these usually means the kind of tickets coming in has changed.

Run: python -m scripts.monitor_report [--recent 200]
"""

import argparse
import json
from collections import Counter

from triage import config


def summarize(rows):
    n = len(rows)
    if n == 0:
        return {}
    conf = [r["confidence"] for r in rows if r.get("confidence") is not None]
    sim = [r["best_similarity"] for r in rows if r.get("best_similarity") is not None]
    return {
        "tickets": n,
        "handoff_rate": round(sum(r["action"] == "handoff" for r in rows) / n, 3),
        "avg_confidence": round(sum(conf) / len(conf), 3) if conf else None,
        "avg_similarity": round(sum(sim) / len(sim), 3) if sim else None,
        "drafts_rejected": sum(bool(r.get("draft_problems")) for r in rows),
        "p95_latency_s": sorted(r["latency_s"] for r in rows)[int(0.95 * (n - 1))],
        "top_reasons": Counter(x.split(":")[0] for r in rows for x in r["reasons"]).most_common(5),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--recent", type=int, default=200)
    args = ap.parse_args()
    path = config.LOG_DIR / "decisions.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    recent, earlier = rows[-args.recent:], rows[:-args.recent]
    a, b = summarize(earlier), summarize(recent)
    print("earlier:", json.dumps(a))
    print("recent: ", json.dumps(b))
    if a and b:
        if abs(b["handoff_rate"] - a["handoff_rate"]) > 0.10:
            print("ALERT: handoff rate moved by more than 10 points")
        if a["avg_similarity"] and b["avg_similarity"] and a["avg_similarity"] - b["avg_similarity"] > 0.05:
            print("ALERT: new tickets look less like past tickets (possible new issue type)")


if __name__ == "__main__":
    main()
