"""Intent classifier: TF-IDF (words + characters) into logistic regression.

Character n-grams matter here: Bitext is full of typos ("camceling", "downlpad") and so are
real tickets. Logistic regression gives probabilities we can threshold for handoff.
"""

from dataclasses import dataclass

import joblib
import numpy as np
import pandas as pd
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from . import config
from .data import normalize

MODEL_PATH = config.ARTIFACTS_DIR / "intent_clf.joblib"


@dataclass
class Prediction:
    intent: str
    confidence: float
    runner_up: str
    runner_up_confidence: float
    category: str


class IntentClassifier:
    def __init__(self):
        self.word = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=2)
        self.char = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True, min_df=3)
        self.clf = LogisticRegression(max_iter=3000, C=10)
        self.intent_to_category: dict[str, str] = {}

    def _features(self, texts, fit=False):
        if fit:
            return hstack([self.word.fit_transform(texts), self.char.fit_transform(texts)]).tocsr()
        return hstack([self.word.transform(texts), self.char.transform(texts)]).tocsr()

    def fit(self, df: pd.DataFrame) -> "IntentClassifier":
        X = self._features(df["text"], fit=True)
        self.clf.fit(X, df["intent"])
        self.intent_to_category = df.groupby("intent")["category"].first().to_dict()
        return self

    def predict_proba(self, raw_texts: list[str]) -> np.ndarray:
        return self.clf.predict_proba(self._features([normalize(t) for t in raw_texts]))

    def predict(self, raw_text: str) -> Prediction:
        p = self.predict_proba([raw_text])[0]
        order = np.argsort(p)[::-1]
        top, second = self.clf.classes_[order[0]], self.clf.classes_[order[1]]
        return Prediction(top, float(p[order[0]]), second, float(p[order[1]]),
                          self.intent_to_category.get(top, "UNKNOWN"))

    @property
    def classes(self):
        return list(self.clf.classes_)

    def save(self, path=MODEL_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)

    @staticmethod
    def load(path=MODEL_PATH) -> "IntentClassifier":
        return joblib.load(path)
