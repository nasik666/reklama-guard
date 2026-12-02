"""Сравнение слоёв на размеченной выборке: rules / ml / llm / full (ансамбль).

    python scripts/evaluate.py --data data/test.jsonl --configs rules ml rules+ml
    python scripts/evaluate.py --data data/test.jsonl --configs rules+ml full --limit 50   # full = с LLM (платно!)

Отчёт: reports/eval.md + reports/eval_errors.jsonl (ошибки для разбора).
Оценивать только на РЕАЛЬНЫХ размеченных данных, не на синтетике.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from sklearn.metrics import f1_score, precision_recall_fscore_support

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reklama.data import load_jsonl  # noqa: E402
from reklama.pipeline import WEAK_CATEGORIES, Analyzer  # noqa: E402
from reklama.taxonomy import CATEGORY_IDS  # noqa: E402

CONFIGS = {
    "rules": ("rules",),
    "ml": ("ml",),
    "rules+ml": ("rules", "ml"),
    "llm": ("llm",),
    "full": ("rules", "ml", "llm"),
}
LABELS = [c for c in CATEGORY_IDS if c not in WEAK_CATEGORIES]


def run(cfg: str, rows: list[dict], ml_path: str) -> tuple[np.ndarray, list[dict], dict]:
    layers = CONFIGS[cfg]
    an = Analyzer(ml_path=ml_path, use_llm="llm" in layers, layers=layers)
    if "llm" in layers and an.llm is None:
        raise SystemExit("LLM недоступна: проверьте ANTHROPIC_API_KEY")
    preds, results = [], []
    t0 = time.time()
    for r in rows:
        res = an.analyze(r["text"], source=r.get("source"))
        got = {v.category for v in res.violations if v.status == "violation"}
        preds.append([int(c in got) for c in LABELS])
        results.append(res.model_dump())
    return np.array(preds), results, {"sec_per_item": (time.time() - t0) / max(1, len(rows))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", nargs="+", required=True)
    ap.add_argument("--configs", nargs="+", default=["rules", "ml", "rules+ml"], choices=list(CONFIGS))
    ap.add_argument("--ml", default="models/ml.joblib")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default="reports/eval.md")
    a = ap.parse_args()

    rows = load_jsonl(*a.data)
    if a.limit:
        rows = rows[: a.limit]
    Y = np.array([[int(c in r.get("labels", [])) for c in LABELS] for r in rows])
    y_any = Y.any(1)

    md = [f"# Оценка на {len(rows)} примерах ({', '.join(a.data)})\n",
          "| Конфигурация | micro-F1 | macro-F1 | Ad-level P | Ad-level R | сек/объявл. |", "|---|---|---|---|---|---|"]
    per_class_md, errors = [], []
    for cfg in a.configs:
        P, results, meta = run(cfg, rows, a.ml)
        p_any = P.any(1)
        tp = int((p_any & y_any).sum())
        ad_p = tp / max(1, p_any.sum())
        ad_r = tp / max(1, y_any.sum())
        md.append(f"| {cfg} | {f1_score(Y, P, average='micro', zero_division=0):.3f} | "
                  f"{f1_score(Y, P, average='macro', zero_division=0):.3f} | {ad_p:.3f} | {ad_r:.3f} | {meta['sec_per_item']:.2f} |")
        p, r, f, s = precision_recall_fscore_support(Y, P, zero_division=0)
        per_class_md += [f"\n### {cfg}\n", "| Категория | P | R | F1 | support |", "|---|---|---|---|---|"]
        per_class_md += [f"| {c} | {p[i]:.2f} | {r[i]:.2f} | {f[i]:.2f} | {s[i]} |" for i, c in enumerate(LABELS)]
        for i, row in enumerate(rows):
            if (P[i] != Y[i]).any():
                errors.append({"config": cfg, "id": row.get("id"), "text": row["text"], "gold": row.get("labels", []),
                               "pred": [c for j, c in enumerate(LABELS) if P[i][j]],
                               "evidence": [[v["category"], [e["quote"] for e in v["evidence"]]] for v in results[i]["violations"]]})

    md.append("\nAd-level — бинарная задача «есть ли хоть одно нарушение» (то, что видит инспектор).")
    md += per_class_md
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("\n".join(md), encoding="utf-8")
    err_path = Path(a.out).with_name("eval_errors.jsonl")
    err_path.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in errors), encoding="utf-8")
    print("\n".join(md[: 3 + len(a.configs)]))
    print(f"\nотчёт -> {a.out}, ошибки -> {err_path} ({len(errors)})")


if __name__ == "__main__":
    main()
