"""Общие функции отображения результата (бот, дашборд)."""

from __future__ import annotations

import html

STATUS_ICON = {"violation": "🔴", "review": "🟡", "clean": "🟢"}
STATUS_RU = {"violation": "Признаки нарушения", "review": "Требует проверки", "clean": "Нарушений не выявлено"}
SOURCE_RU = {"rules": "правило", "ml": "ML", "llm": "AI-юрист"}


def _esc(s: str) -> str:
    return html.escape(s, quote=False)


def telegram_html(res: dict, max_len: int = 3900) -> str:
    lines = [f"{STATUS_ICON[res['status']]} <b>{STATUS_RU[res['status']]}</b> — риск {res['risk_score']:.0%}",
             f"<i>язык: {res['lang']}, слои: {', '.join(res['layers_used'])}</i>"]
    for v in res["violations"]:
        arts = ", ".join(map(str, v["articles"]))
        lines.append(f"\n{STATUS_ICON[v['status']]} <b>{_esc(v['name_ru'])}</b> ({v['confidence']:.0%}) — ст. {arts} ЗРУ-776")
        if v.get("explanation"):
            lines.append(_esc(v["explanation"]))
        quotes = list(dict.fromkeys(e["quote"] for e in v["evidence"] if e["quote"] and e["source"] != "ml"))[:3]
        for q in quotes:
            lines.append(f"  › «{_esc(q[:150])}»")
    if res.get("summary"):
        lines.append(f"\n📝 {_esc(res['summary'])}")
    if res.get("errors"):
        lines.append(f"\n⚠️ {_esc('; '.join(f'{k}: {v[:100]}' for k, v in res['errors'].items()))}")
    # обрезаем целыми строками, чтобы не разрезать HTML-тег (Telegram отклонит сообщение)
    while len("\n".join(lines)) > max_len and len(lines) > 2:
        lines.pop(-2 if lines[-1] == "…" else -1)
        if lines[-1] != "…":
            lines.append("…")
    return "\n".join(lines)


def highlight_html(text: str, res: dict) -> str:
    """Подсветка цитат-доказательств в исходном тексте (для дашборда)."""
    spans = []
    for v in res["violations"]:
        for e in v["evidence"]:
            if e.get("in_text", "original") == "original" and e.get("start") is not None and e["end"] > e["start"]:
                spans.append((e["start"], e["end"], v["name_ru"], v["status"]))
    spans.sort()
    out, pos = [], 0
    for s, e, name, status in spans:
        if s < pos:
            continue
        color = "#ffb3b3" if status == "violation" else "#ffe9a8"
        out.append(html.escape(text[pos:s]))
        out.append(f'<mark style="background:{color}" title="{html.escape(name)}">{html.escape(text[s:e])}</mark>')
        pos = e
    out.append(html.escape(text[pos:]))
    return "".join(out).replace("\n", "<br>")
