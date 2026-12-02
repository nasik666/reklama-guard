"""Извлечение контактов рекламодателя из текста: телефоны, Telegram-юзернеймы, ссылки, Instagram.

Нужно для «связей нарушителей»: один и тот же телефон или @бот в рекламе в разных каналах
указывает на одного рекламодателя, и Комитет может работать с ним, а не с каждым каналом отдельно.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Коды мобильных операторов Узбекистана (без ведущего 998)
_UZ_CODES = {"20", "33", "50", "55", "61", "62", "65", "66", "67", "69", "70", "71", "72", "73", "74",
             "75", "76", "77", "78", "79", "88", "90", "91", "93", "94", "95", "97", "98", "99"}
_PHONE_RE = re.compile(
    r"(?<![\d+])(?:\+?\s?998[\s\-.]*)?\(?(\d{2})\)?[\s\-.]*(\d{3})[\s\-.]*(\d{2})[\s\-.]*(\d{2})(?!\d)"
)
_TG_LINK_RE = re.compile(r"(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me)/(?:s/)?([A-Za-z][A-Za-z0-9_]{3,31})", re.I)
_USERNAME_RE = re.compile(r"(?<![\w.@/])@([A-Za-z][A-Za-z0-9_]{3,31})\b")
_IG_RE = re.compile(r"(?:https?://)?(?:www\.)?instagram\.com/([A-Za-z0-9_.]{2,30})", re.I)
_URL_RE = re.compile(
    r"(?<![@\w.-])(?:https?://)?(?:www\.)?((?:[a-z0-9-]+\.)+(?:uz|com|ru|net|org|io|me|bet|site|online|shop|store|app|pro|club|top|xyz))"
    r"(?:/[^\s)\]»\"']*)?", re.I)
_SKIP_DOMAINS = {"t.me", "telegram.me", "instagram.com", "lex.uz", "gov.uz", "my.gov.uz",
                 # платформы — не рекламодатели (их ссылки есть в подвале почти каждого поста)
                 "youtube.com", "youtu.be", "facebook.com", "fb.com", "x.com", "twitter.com", "tiktok.com",
                 "vk.com", "ok.ru", "play.google.com", "apps.apple.com", "google.com", "goo.gl", "bit.ly",
                 # карты: ссылкой указывают адрес, а не рекламодателя
                 "yandex.uz", "yandex.ru", "yandex.com", "maps.google.com", "maps.app.goo.gl", "2gis.uz", "2gis.ru"}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


@dataclass(frozen=True)
class Entity:
    kind: str   # phone | telegram | instagram | domain
    value: str  # нормализованное значение: 998XXXXXXXXX, имя пользователя в нижнем регистре, домен
    raw: str    # как написано в тексте


def _own_family(name: str, own: str) -> bool:
    """Ссылка канала на самого себя или на свои же ресурсы: qalampir -> qalampir_english, spotuz -> spot.uz,
    kunuzofficial -> kun.uz. Такие ссылки — подпись канала, а не контакт рекламодателя."""
    a, o = _norm(name), _norm(own)
    if not a or not o:
        return False
    return a == o or (min(len(a), len(o)) >= 5 and (a.startswith(o) or o.startswith(a)))


def extract_entities(text: str, own_channel: str | None = None) -> list[Entity]:
    """Контакты из текста без дублей. own_channel — сам канал-источник (ссылки на себя не считаем связью)."""
    text = text or ""
    own = (own_channel or "").lstrip("@").lower()
    out: dict[tuple[str, str], Entity] = {}

    def add(kind: str, value: str, raw: str) -> None:
        out.setdefault((kind, value), Entity(kind, value, raw.strip()))

    for m in _PHONE_RE.finditer(text):
        code = m.group(1)
        has_prefix = "998" in m.group(0)
        if code in _UZ_CODES or has_prefix:
            add("phone", "998" + "".join(m.groups()), m.group(0))
    tg_spans = []
    for m in _TG_LINK_RE.finditer(text):
        tg_spans.append(m.span())
        name = m.group(1).lower()
        if not _own_family(name, own) and name not in ("joinchat", "share", "addstickers", "proxy"):
            add("telegram", name, m.group(0))
    for m in _USERNAME_RE.finditer(text):
        name = m.group(1).lower()
        if not _own_family(name, own):
            add("telegram", name, m.group(0))
    ig_spans = []
    for m in _IG_RE.finditer(text):
        ig_spans.append(m.span())
        name = m.group(1).rstrip(".").lower()
        if name not in ("p", "reel", "stories", "explore") and not _own_family(name, own):
            add("instagram", name, m.group(0))
    for m in _URL_RE.finditer(text):
        if any(s <= m.start() < e for s, e in tg_spans + ig_spans):
            continue
        dom = m.group(1).lower()
        d = dom.removeprefix("www.")
        own_site = any(_own_family(x, own) for x in (d, d.split(".")[0], d.rsplit(".", 1)[0]))
        is_map = dom.startswith("maps.") or ".maps." in dom
        if dom not in _SKIP_DOMAINS and not dom.endswith(".gov.uz") and not own_site and not is_map:
            add("domain", dom, m.group(0))
    return list(out.values())
