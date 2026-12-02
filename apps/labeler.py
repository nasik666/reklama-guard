"""Быстрая ручная разметка.

    streamlit run apps/labeler.py -- --input data/raw_telegram.jsonl --output data/test.jsonl

Подсказки модели показываются, но размечайте по закону, а не по подсказкам.
Двое размечают одну и ту же выборку из 50 объявлений, чтобы оценить согласие (Cohen's kappa).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from reklama.pipeline import Analyzer  # noqa: E402
from reklama.taxonomy import CATEGORIES  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--input", required=True)
ap.add_argument("--output", required=True)
args = ap.parse_args()

st.set_page_config(page_title="Разметка", layout="wide")
rows = [json.loads(l) for l in Path(args.input).read_text(encoding="utf-8").splitlines() if l.strip()]
out_path = Path(args.output)
done = {json.loads(l)["id"] for l in out_path.read_text(encoding="utf-8").splitlines() if l.strip()} if out_path.exists() else set()
todo = [r for r in rows if r["id"] not in done]


@st.cache_resource
def analyzer():
    return Analyzer(use_llm=False)


st.write(f"Размечено **{len(done)}** / {len(rows)}")
if not todo:
    st.success("Всё размечено")
    st.stop()

row = todo[0]
st.markdown(f"**{row['id']}** · {row.get('url') or ''}")
st.text_area("Текст", row["text"], height=220, disabled=True)
hint = analyzer().analyze(row["text"])
st.caption("Подсказка (правила+ML): " + (", ".join(f"{v.category} {v.confidence:.2f}" for v in hint.violations) or "—"))

with st.form("label", clear_on_submit=True):
    picked = [c.id for c in CATEGORIES if st.checkbox(f"{c.name_ru} (ст. {', '.join(map(str, c.articles))})", key=c.id)]
    c1, c2, c3 = st.columns(3)
    save = c1.form_submit_button("Сохранить", type="primary")
    clean = c2.form_submit_button("Чистая реклама")
    skip = c3.form_submit_button("Не реклама / пропустить")
if save or clean or skip:
    rec = {**row, "labels": picked if save else [], "is_ad": not skip}
    with out_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    st.rerun()
