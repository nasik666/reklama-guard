"""Дашборд инспектора.  streamlit run apps/dashboard.py"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from apps.format import SOURCE_RU, STATUS_ICON, STATUS_RU, highlight_html  # noqa: E402
from reklama.pipeline import Analyzer  # noqa: E402
from reklama.taxonomy import BY_ID  # noqa: E402

st.set_page_config(page_title="Reklama Guard", page_icon="🛡️", layout="wide")


@st.cache_resource
def analyzer() -> Analyzer:
    return Analyzer()


an = analyzer()
st.title("🛡️ Reklama Guard — мониторинг недобросовестной рекламы")
st.caption(f"Закон РУз «О рекламе» ЗРУ-776 · слои: правила{' · ML' if an.ml else ''}{' · AI-юрист (LLM)' if an.llm else ''}")

tab1, tab2 = st.tabs(["Проверить объявление", "Пакетный мониторинг"])

with tab1:
    c1, c2 = st.columns([3, 2])
    with c1:
        text = st.text_area("Текст рекламы (uz / ru)", height=180,
                            placeholder="Masalan: Kuniga 500 000 so'm ishlang! Sarmoyasiz, kafolatlangan daromad...")
        img = st.file_uploader("…или скриншот / баннер", type=["jpg", "jpeg", "png", "webp"])
        use_llm = st.toggle("AI-юрист (LLM)", value=an.llm is not None, disabled=an.llm is None)
        go = st.button("Проверить", type="primary")
    if go and (text.strip() or img):
        with st.spinner("Анализ..."):
            res = an.analyze(text, image=img.getvalue() if img else None,
                             image_media_type=img.type if img else "image/jpeg", use_llm=use_llm).model_dump()
        with c2:
            st.metric("Риск", f"{res['risk_score']:.0%}", STATUS_RU[res["status"]], delta_color="off")
            st.write(f"{STATUS_ICON[res['status']]} **{STATUS_RU[res['status']]}** · язык `{res['lang']}` · {res['latency_ms']} мс")
            if res.get("summary"):
                st.info(res["summary"])
        st.markdown("#### Текст с подсветкой доказательств")
        st.markdown(f"<div style='padding:12px;border:1px solid #ddd;border-radius:8px'>{highlight_html(res['text'], res)}</div>",
                    unsafe_allow_html=True)
        st.markdown("#### Выявленные признаки")
        for v in res["violations"]:
            with st.expander(f"{STATUS_ICON[v['status']]} {v['name_ru']} — {v['confidence']:.0%} · ст. {', '.join(map(str, v['articles']))}",
                             expanded=v["status"] == "violation"):
                if v.get("explanation"):
                    st.write(v["explanation"])
                st.caption("Вклад слоёв: " + ", ".join(f"{SOURCE_RU[k]} {s:.2f}" for k, s in v["layer_scores"].items()))
                for e in v["evidence"]:
                    st.markdown(f"- *{SOURCE_RU[e['source']]}*: «{e['quote']}»" + (f" — {e['note']}" if e.get("note") else ""))
        if res["errors"]:
            st.warning(res["errors"])

with tab2:
    st.write("Загрузите JSONL/CSV с колонкой `text` (например, результат scripts/collect_telegram.py).")
    up = st.file_uploader("Файл", type=["jsonl", "csv"], key="batch")
    batch_llm = st.toggle("С LLM (медленнее, платно)", value=False, disabled=an.llm is None, key="batch_llm")
    limit = st.number_input("Максимум объявлений", 10, 5000, 300)
    if up and st.button("Запустить мониторинг"):
        df = pd.read_csv(up) if up.name.endswith(".csv") else pd.DataFrame([json.loads(l) for l in up.getvalue().decode().splitlines() if l.strip()])
        df = df.head(int(limit))
        prog = st.progress(0.0)
        out = []
        for i, row in enumerate(df.itertuples()):
            r = an.analyze(str(row.text), source=getattr(row, "source", None), use_llm=batch_llm)
            out.append({"status": r.status, "risk": r.risk_score,
                        "categories": ", ".join(v.category for v in r.violations if v.status == "violation"),
                        "evidence": " | ".join(e.quote for v in r.violations for e in v.evidence if e.quote and e.source != "ml")[:200],
                        "url": getattr(row, "url", None), "text": str(row.text)[:300]})
            prog.progress((i + 1) / len(df))
        res_df = pd.DataFrame(out).sort_values("risk", ascending=False)
        m1, m2, m3 = st.columns(3)
        m1.metric("Проверено", len(res_df))
        m2.metric("🔴 Нарушения", int((res_df.status == "violation").sum()))
        m3.metric("🟡 На проверку", int((res_df.status == "review").sum()))
        cnt = Counter(c for cs in res_df.categories for c in cs.split(", ") if c)
        if cnt:
            st.bar_chart(pd.Series({BY_ID[k].name_ru: v for k, v in cnt.most_common()}, name="Нарушения"), horizontal=True)
        st.dataframe(res_df, use_container_width=True)
        st.download_button("Скачать CSV", res_df.to_csv(index=False).encode(), "monitoring.csv", "text/csv")
