"""Run the full agent (with reply drafting) and save every draft for hand grading.

Tickets: every challenge-test ticket the router sends to auto-reply, plus 30 random tickets
from the Bitext test split. Each draft is saved with the automatic check results; the hand
grades live in eval/results/reply_grades.csv and are scored by eval/score_replies.py.

Run: python -m eval.eval_replies
"""

import json
import time
from pathlib import Path

from triage import data
from triage.graph import triage

HERE = Path(__file__).parent
OUT = HERE / "results"


def main():
    rows = [json.loads(x) for x in (OUT / "handoff_test_rows.jsonl").read_text().splitlines()]
    tickets = [{"id": r["id"], "source": "challenge", "text": r["text"], "expected_intent": r["expected_intent"]}
               for r in rows if not r["state"]["reasons"]]
    df = data.load_split()
    sample = df[df["split"] == "test"].sample(30, random_state=7)
    tickets += [{"id": f"B{i:03d}", "source": "bitext", "text": t, "expected_intent": y}
                for i, (t, y) in enumerate(zip(sample["instruction"], sample["intent"]), 1)]

    out = []
    for t in tickets:
        start = time.perf_counter()
        s = triage(t["text"])
        out.append({**t, "action": s["action"], "intent": s.get("intent"), "draft": s.get("draft"),
                    "draft_problems": s.get("draft_problems"), "attempts": s.get("attempts"),
                    "reasons": s.get("reasons"), "seconds": round(time.perf_counter() - start, 1)})
        print(t["id"], s["action"], s.get("attempts"), s.get("draft_problems"), flush=True)
    with open(OUT / "replies.jsonl", "w") as f:
        for r in out:
            f.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    main()
