"""Draws docs/handoff_results.png from eval/results/handoff_test.json."""

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
res = json.loads((ROOT / "eval/results/handoff_test.json").read_text())
setups = [("always_auto", "No triage\n(bot answers everything)"),
          ("classifier_only", "Intent classifier only"),
          ("rules_no_llm", "+ keyword rules and\nsimilarity check"),
          ("full_agent", "+ LLM review\n(full agent)")]
missed = [res[k]["confusion"]["missed_handoff"] for k, _ in setups]
needless = [res[k]["confusion"]["needless_handoff"] for k, _ in setups]
risky = [len(res[k]["dangerous_misses"]) for k, _ in setups]

BLUE, ORANGE, TEXT, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e5e5e5"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": TEXT,
                     "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": TEXT})
fig, ax = plt.subplots(figsize=(9, 4.8), dpi=200)
y = np.arange(len(setups))[::-1]
h = 0.36
b1 = ax.barh(y + h / 2 + 0.01, missed, h, color=BLUE, label="Missed: should have gone to a person (of 67)")
b2 = ax.barh(y - h / 2 - 0.01, needless, h, color=ORANGE, label="Needless: sent to a person, bot could have answered (of 53)")
for bars, vals in ((b1, missed), (b2, needless)):
    for bar, v in zip(bars, vals):
        ax.text(bar.get_width() + 0.8, bar.get_y() + bar.get_height() / 2, str(v), va="center", fontsize=10, color=TEXT)
for yi, r in zip(y, risky):
    ax.text(74, yi, f"{r} risky tickets\nauto-answered" if r else "0 risky tickets\nauto-answered",
            va="center", ha="left", fontsize=9, color=MUTED)
ax.set_yticks(y, [s for _, s in setups])
ax.set_xlim(0, 90)
ax.set_xticks([0, 10, 20, 30, 40, 50, 60, 70])
ax.set_xlabel("Tickets (120 hand-written test tickets)")
ax.grid(axis="x", color=GRID, linewidth=0.8)
ax.set_axisbelow(True)
for s in ("top", "right", "left"):
    ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color(GRID)
ax.tick_params(axis="y", length=0)
ax.set_title("Each layer catches more tickets that a person should handle", loc="left", fontsize=13, pad=28)
ax.legend(loc="upper left", bbox_to_anchor=(0, 1.08), ncol=1, frameon=False, fontsize=9)
fig.tight_layout()
fig.savefig(ROOT / "docs/handoff_results.png", facecolor="white")
