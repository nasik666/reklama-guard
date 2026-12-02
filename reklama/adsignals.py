"""Бесплатная оценка «похоже ли это на рекламу» — без LLM, для сортировки ленты.

Признаки: цена, телефон, чужой контакт (@канал, сайт), рекламная лексика (uz латиница/кириллица, ru),
срабатывания правил закона. score >= 2 — «похоже на рекламу».
"""

from __future__ import annotations

import re

from .entities import extract_entities
from .normalize import normalize
from .rules import apply_rules

PRICE = re.compile(r"\d[\d\s.,]*\s?(?:so['ʻ‘’]?m|сўм|сум|sum\b|ming\b|минг\b|\$|usd\b|у\.е|млн|mln)", re.I)
AD_WORDS = re.compile(
    r"#?reklama|#?реклама|chegirma|чегирма|aksiya|акция|buyurtma|буюртма|promo\s?kod|промокод|skidka|скидк|"
    r"yetkazib\s+berish|етказиб\s+бериш|доставк|sotuv|сотув|сотилади|sotiladi|продаж|продаю|bonus|бонус|"
    r"ro['ʻ‘’]yxatdan\s+o['ʻ‘’]t|рўйхатдан\s+ўт|kursga\s+yozil|курсга\s+ёзил|obuna\s+bo['ʻ‘’]ling|обуна\s+бўлинг|"
    r"narxi|нархи|цена|рассрочк|nasiya|насия|kredit|кредит|ipoteka|ипотек|bo['ʻ‘’]lib\s+to['ʻ‘’]lash|бўлиб\s+тўлаш", re.I)


def ad_signals(text: str, channel: str | None = None) -> tuple[int, list[str]]:
    text = text or ""
    sig = []
    if PRICE.search(text):
        sig.append("price")
    ents = extract_entities(text, own_channel=channel)
    if any(e.kind == "phone" for e in ents):
        sig.append("phone")
    if any(e.kind in ("telegram", "instagram", "domain") for e in ents):
        sig.append("contact")
    words = {m.group(0).lower() for m in AD_WORDS.finditer(text)}
    if words:
        sig.append("ad_words")
    if any(h.category != "language_requirement" for h in apply_rules(normalize(text))):
        sig.append("rules")
    score = len(sig) + (2 if any(w.strip("#") in ("reklama", "реклама") for w in words) else 0)
    return score, sig
