"""RAG over past resolved tickets.

The knowledge base is the training split of Bitext: each row is a past ticket plus the reply
that resolved it. We embed the ticket text, find the closest past tickets to a new one, and
hand their replies to the LLM as examples of how this kind of issue gets answered.

The best similarity score is also used as an "is this like anything we've seen?" signal.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import config, llm

EMB_PATH = config.ARTIFACTS_DIR / "kb_embeddings.npy"
KB_PATH = config.ARTIFACTS_DIR / "kb.csv"


@dataclass
class Hit:
    ticket: str
    reply: str
    intent: str
    score: float


class Retriever:
    def __init__(self, kb: pd.DataFrame, emb: np.ndarray):
        self.kb, self.emb = kb.reset_index(drop=True), emb

    @classmethod
    def build(cls, train: pd.DataFrame) -> "Retriever":
        # One row per distinct ticket text keeps near-copies from crowding the top results.
        kb = train.drop_duplicates("group")[["instruction", "response", "intent"]].reset_index(drop=True)
        emb = llm.embed(kb["instruction"].tolist(), prefix="search_document: ")
        config.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        np.save(EMB_PATH, emb)
        kb.to_csv(KB_PATH, index=False)
        return cls(kb, emb)

    @classmethod
    def load(cls) -> "Retriever":
        return cls(pd.read_csv(KB_PATH), np.load(EMB_PATH))

    def neighbors(self, text: str, k: int = 50) -> list[Hit]:
        """The k closest past tickets, best first."""
        q = llm.embed([text], prefix="search_query: ")[0]
        scores = self.emb @ q
        idx = np.argpartition(-scores, k)[:k]
        idx = idx[np.argsort(-scores[idx])]
        return [Hit(self.kb.at[i, "instruction"], self.kb.at[i, "response"], self.kb.at[i, "intent"],
                    float(scores[i])) for i in idx]


def knn_vote(hits: list[Hit], classes: list[str], k: int, temperature: float) -> np.ndarray:
    """Turn the k nearest past tickets into a probability over intents (closer = more weight)."""
    top = hits[:k]
    w = np.exp((np.array([h.score for h in top]) - top[0].score) / temperature)
    pos = {c: i for i, c in enumerate(classes)}
    out = np.zeros(len(classes))
    for h, wi in zip(top, w):
        out[pos[h.intent]] += wi
    return out / out.sum()
