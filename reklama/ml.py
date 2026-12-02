"""Слой 2: multi-label классификатор.

encoder="tfidf" — word(1-2) + char_wb(2-5) TF-IDF, работает без GPU и интернета, устойчив к смеси
                  латиницы/кириллицы и опечаткам; объяснения — топ слов с наибольшим вкладом.
encoder="e5"    — эмбеддинги intfloat/multilingual-e5-base (нужны torch + transformers).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.multiclass import OneVsRestClassifier
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import MultiLabelBinarizer

from .taxonomy import CATEGORY_IDS


class E5Encoder:
    """sklearn-совместимый трансформер: тексты -> L2-нормированные эмбеддинги."""

    def __init__(self, model_name: str = "intfloat/multilingual-e5-base", batch_size: int = 32, device: str | None = None):
        self.model_name = model_name
        self.batch_size = batch_size
        self.device = device
        self._tok = self._model = None

    def _load(self):
        if self._model is None:
            import torch
            from transformers import AutoModel, AutoTokenizer

            self.device = self.device or ("cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu")
            self._tok = AutoTokenizer.from_pretrained(self.model_name)
            self._model = AutoModel.from_pretrained(self.model_name).to(self.device).eval()

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        import torch

        self._load()
        out = []
        for i in range(0, len(X), self.batch_size):
            batch = [f"query: {t}" for t in X[i : i + self.batch_size]]
            enc = self._tok(batch, padding=True, truncation=True, max_length=512, return_tensors="pt").to(self.device)
            with torch.no_grad():
                h = self._model(**enc).last_hidden_state
            mask = enc["attention_mask"].unsqueeze(-1).float()
            emb = (h * mask).sum(1) / mask.sum(1)
            out.append(torch.nn.functional.normalize(emb, dim=-1).cpu().numpy())
        return np.vstack(out)

    def __getstate__(self):  # не сохраняем веса модели в joblib
        return {k: v for k, v in self.__dict__.items() if k not in ("_tok", "_model")} | {"_tok": None, "_model": None}


def _build_features(encoder: str):
    if encoder == "tfidf":
        return FeatureUnion([
            ("word", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=1, sublinear_tf=True, lowercase=True)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=1, sublinear_tf=True, lowercase=True, max_features=200_000)),
        ])
    if encoder == "e5":
        return E5Encoder()
    raise ValueError(f"unknown encoder {encoder!r}")


@dataclass
class MLClassifier:
    pipeline: Pipeline
    labels: list[str]
    encoder: str
    thresholds: dict[str, float] = field(default_factory=dict)

    @classmethod
    def train(cls, texts: list[str], label_lists: list[list[str]], encoder: str = "tfidf", C: float = 4.0) -> "MLClassifier":
        mlb = MultiLabelBinarizer(classes=CATEGORY_IDS)
        Y = mlb.fit_transform(label_lists)
        clf = OneVsRestClassifier(LogisticRegression(C=C, class_weight="balanced", max_iter=3000))
        pipe = Pipeline([("features", _build_features(encoder)), ("clf", clf)])
        pipe.fit(texts, Y)
        return cls(pipeline=pipe, labels=list(mlb.classes_), encoder=encoder)

    def predict_proba(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self.pipeline.predict_proba(texts))

    def scores(self, text: str) -> dict[str, float]:
        probs = self.predict_proba([text])[0]
        return {lab: float(p) for lab, p in zip(self.labels, probs)}

    def explain(self, text: str, label: str, k: int = 5) -> list[str]:
        """Топ-k словесных n-грамм с наибольшим положительным вкладом в класс (только tfidf)."""
        if self.encoder != "tfidf":
            return []
        feats: FeatureUnion = self.pipeline.named_steps["features"]
        est = self.pipeline.named_steps["clf"].estimators_[self.labels.index(label)]
        if not hasattr(est, "coef_"):
            return []  # класс не встречался в обучении
        x = feats.transform([text]).tocsr()
        names = getattr(self, "_names", None)
        if names is None:  # ~200k имён признаков: строим один раз, а не на каждый текст
            names = self._names = feats.get_feature_names_out()
        coef = est.coef_[0]
        contrib = [(x.data[i] * coef[j], names[j]) for i, j in enumerate(x.indices) if names[j].startswith("word__")]
        contrib.sort(reverse=True)
        return [n.removeprefix("word__") for c, n in contrib[:k] if c > 0]

    def save(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)

    @staticmethod
    def load(path: str | Path) -> "MLClassifier":
        return joblib.load(path)
