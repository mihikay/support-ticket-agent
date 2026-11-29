"""Routing accuracy of the intent classifier on the held-out Bitext test split.

Run: python -m eval.eval_classifier
"""

import json
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, classification_report, f1_score

from triage import data
from triage.classifier import IntentClassifier

OUT = Path(__file__).parent / "results"


def closeness_buckets(df, test, correct):
    """Is the high score just memorization? Bucket test tickets by how close their nearest
    training ticket is (character TF-IDF cosine) and report accuracy in each bucket."""
    train = df[df["split"] == "train"]
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True).fit(train["text"])
    tr, te = vec.transform(train["text"]), vec.transform(test["text"])
    nearest = np.asarray((te @ tr.T).max(axis=1).todense()).ravel()
    out = {}
    for lo, hi in [(0, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.01)]:
        m = (nearest >= lo) & (nearest < hi)
        if m.sum():
            out[f"{lo:.1f}-{min(hi, 1.0):.1f}"] = {"n": int(m.sum()), "accuracy": round(float(correct[m].mean()), 4)}
    return out


def main():
    df = data.load_split()
    clf = IntentClassifier.load()
    results = {}
    for split in ("val", "test"):
        part = df[df["split"] == split]
        proba = clf.predict_proba(part["instruction"].tolist())
        pred = np.array(clf.classes)[proba.argmax(1)]
        conf = proba.max(1)
        y = part["intent"].to_numpy()
        cat_pred = np.array([clf.intent_to_category[p] for p in pred])
        errors = Counter(f"{a} -> {b}" for a, b in zip(y, pred) if a != b)
        results[split] = {
            "n": int(len(part)),
            "intent_accuracy": round(accuracy_score(y, pred), 4),
            "intent_macro_f1": round(f1_score(y, pred, average="macro"), 4),
            "category_accuracy": round(accuracy_score(part["category"], cat_pred), 4),
            "share_below_0.5_confidence": round(float((conf < 0.5).mean()), 4),
            "accuracy_when_confidence_ge_0.5": round(float((pred == y)[conf >= 0.5].mean()), 4),
            "top_confusions": errors.most_common(8),
        }
        if split == "test":
            rep = classification_report(y, pred, output_dict=True)
            results["test_per_intent_f1"] = {k: round(v["f1-score"], 3) for k, v in rep.items()
                                             if k not in ("accuracy", "macro avg", "weighted avg")}
            results["test_by_closeness_to_train"] = closeness_buckets(df, part, pred == y)
    OUT.mkdir(exist_ok=True)
    (OUT / "classifier.json").write_text(json.dumps(results, indent=2))
    print(json.dumps({k: v for k, v in results.items() if k != "test_per_intent_f1"}, indent=2))
    worst = sorted(results["test_per_intent_f1"].items(), key=lambda kv: kv[1])[:5]
    print("lowest per-intent F1 on test:", worst)
    print("test accuracy by closeness to nearest training ticket:", results["test_by_closeness_to_train"])


if __name__ == "__main__":
    main()
