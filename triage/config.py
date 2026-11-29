"""Paths, model names and decision thresholds in one place."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
ARTIFACTS_DIR = ROOT / "artifacts"
LOG_DIR = ROOT / "logs"

DATASET_URL = (
    "https://huggingface.co/datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset/"
    "resolve/main/Bitext_Sample_Customer_Support_Training_Dataset_27K_responses-v11.csv"
)
DATASET_SHA256 = "6f81102b0100b97b8468eb04368033a23206bf1fde9d53500d5806ec1001a434"
RAW_CSV = RAW_DIR / "bitext.csv"

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
CHAT_MODEL = os.environ.get("CHAT_MODEL", "qwen2.5:3b")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "nomic-embed-text")

SEED = 42

# Intents that always go to a person, whatever the confidence (see eval/HANDOFF_POLICY.md).
HUMAN_INTENTS = {"contact_human_agent", "complaint"}

# Decision thresholds. Tuned on the Bitext validation split and the dev challenge set only,
# never on the test sets. eval/results/tuning_notes.md has the numbers behind them.
MIN_CONFIDENCE = float(os.environ.get("MIN_CONFIDENCE", "0.25"))
# Below this similarity to every past ticket, the ticket is treated as unfamiliar (out of scope).
MIN_SIMILARITY = float(os.environ.get("MIN_SIMILARITY", "0.55"))
# The LLM's "out of scope" vote only counts when the classifier is also not confident.
# (Alone, the 3B model sometimes calls plain support questions out of scope.)
OOS_LLM_MAX_CONFIDENCE = 0.90

# Intent = average of the TF-IDF classifier and a vote of the nearest past tickets.
ENSEMBLE_WEIGHT = 0.5  # weight on the classifier; the rest goes to the neighbor vote
KNN_K = 10
KNN_TEMPERATURE = 0.05
N_NEIGHBORS = 50  # pulled once per ticket, reused for the vote and for reply examples
N_EXAMPLES = 3
