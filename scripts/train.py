"""Обучение ML-слоя.

    python scripts/train.py --data data/seed.jsonl data/synthetic.jsonl
    python scripts/train.py --data data/train.jsonl --encoder e5 --out models/ml_e5.joblib
    python scripts/train.py --data data/train.jsonl --cv 5    # кросс-валидация вместо hold-out
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from sklearn.metrics import classification_report, f1_score
from sklearn.model_selection import KFold, train_test_split

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reklama.data import load_jsonl  # noqa: E402
from reklama.ml import MLClassifier  # noqa: E402
from reklama.normalize import normalize  # noqa: E402
from reklama.pipeline import WEAK_CATEGORIES  # noqa: E402
from reklama.taxonomy import CATEGORY_IDS  # noqa: E402


def binarize(label_lists, labels):
    return np.array([[int(l in ls) for l in labels] for ls in label_lists])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", nargs="+", required=True)
    ap.add_argument("--encoder", default="tfidf", choices=["tfidf", "e5"])
    ap.add_argument("--out", default="models/ml.joblib")
    ap.add_argument("--val", type=float, default=0.2, help="доля hold-out (0 — без валидации)")
    ap.add_argument("--cv", type=int, default=0, help="k-fold кросс-валидация")
    ap.add_argument("--threshold", type=float, default=0.5)
    a = ap.parse_args()

    rows = load_jsonl(*a.data)
    texts = [normalize(r["text"]).text for r in rows]
    labels = [[l for l in r.get("labels", []) if l not in WEAK_CATEGORIES] for r in rows]
    eval_labels = [c for c in CATEGORY_IDS if c not in WEAK_CATEGORIES]
    print(f"{len(rows)} примеров, encoder={a.encoder}")

    def report(y_true_lists, probs, labs):
        yt = binarize(y_true_lists, labs)
        yp = (probs >= a.threshold).astype(int)
        print(classification_report(yt, yp, target_names=labs, zero_division=0))
        print(f"micro-F1={f1_score(yt, yp, average='micro', zero_division=0):.3f}  "
              f"macro-F1={f1_score(yt, yp, average='macro', zero_division=0):.3f}")

    if a.cv:
        all_true, all_probs = [], []
        for tr, te in KFold(a.cv, shuffle=True, random_state=42).split(texts):
            m = MLClassifier.train([texts[i] for i in tr], [labels[i] for i in tr], encoder=a.encoder)
            p = m.predict_proba([texts[i] for i in te])
            idx = [m.labels.index(l) for l in eval_labels]
            all_probs.append(p[:, idx])
            all_true += [labels[i] for i in te]
        report(all_true, np.vstack(all_probs), eval_labels)
    elif a.val > 0:
        tr_x, te_x, tr_y, te_y = train_test_split(texts, labels, test_size=a.val, random_state=42)
        m = MLClassifier.train(tr_x, tr_y, encoder=a.encoder)
        idx = [m.labels.index(l) for l in eval_labels]
        report(te_y, m.predict_proba(te_x)[:, idx], eval_labels)

    model = MLClassifier.train(texts, labels, encoder=a.encoder)
    model.save(a.out)
    print(f"модель (на всех данных) сохранена -> {a.out}")


if __name__ == "__main__":
    main()
