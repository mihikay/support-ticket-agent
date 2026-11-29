"""Download data, split it, train the classifier, and build the retrieval index.

Run: python -m scripts.train
"""

import time

from triage import config, data
from triage.classifier import IntentClassifier
from triage.retriever import Retriever


def main():
    df = data.prepare()
    counts = df["split"].value_counts().to_dict()
    print(f"rows={len(df)} groups={df['group'].nunique()} split={counts}")
    train = df[df["split"] == "train"]

    t = time.time()
    clf = IntentClassifier().fit(train)
    clf.save()
    print(f"classifier trained in {time.time() - t:.1f}s")

    t = time.time()
    r = Retriever.build(train)
    print(f"retrieval index: {len(r.kb)} past tickets embedded in {time.time() - t:.0f}s")


if __name__ == "__main__":
    main()
