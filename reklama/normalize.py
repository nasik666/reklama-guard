"""Нормализация текста: апострофы, определение языка/письма, узбекская кириллица -> латиница."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# Все варианты апострофа в o‘zbek / g‘alaba / ma'lumot приводим к ASCII '
_APOSTROPHES = "ʻʼ‘’`´ʹ′‛"
_APOS_RE = re.compile(f"[{_APOSTROPHES}]")

_UZ_CYRL_ONLY = set("ўқғҳЎҚҒҲ")
_UZ_LATN_MARKERS = re.compile(
    r"\b(?:va|uchun|bilan|bu|eng|faqat|bepul|chegirma|narx\w*|so'm|sotuv\w*|yangi|siz\w*|"
    r"bizning|hozir|kerak|bor|yo'q|qiling|oling|buyurtma\w*|yetkazib|mahsulot\w*|xizmat\w*)\b",
    re.I,
)
_UZ_SUFFIXES = re.compile(r"\b[a-z']{2,}(?:lar|larni|larga|ning|dagi|ga|dan|ni|ingiz|imiz|siz|miz|adi|ladi|ish|gan|li)\b", re.I)
_RU_MARKERS = re.compile(
    r"\b(?:и|в|на|для|это|что|как|только|скидк\w*|цена|купи\w*|заказ\w*|доставк\w*|"
    r"бесплатн\w*|наш\w*|вы|вас|ваш\w*|звоните|пишите)\b",
    re.I,
)
_UZ_CYRL_WORDS = re.compile(
    r"\b(?:ва|учун|билан|бу|энг|фақат|бепул|чегирма|нарх\w*|сўм|янги|сиз\w*|бизнинг|ҳозир|керак)\b",
    re.I,
)

# Официальная таблица соответствия (1995) с упрощениями для е/ц.
_CYR2LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "'", "ы": "i", "ь": "", "э": "e", "ю": "yu",
    "я": "ya", "ў": "o'", "қ": "q", "ғ": "g'", "ҳ": "h",
}
_VOWELS_CYR = set("аеёиоуэюяўАЕЁИОУЭЮЯЎ")


# Визуально одинаковые буквы (гомоглифы): «1хВеt» (х, В, е — кириллица) должно ловиться как «1xBet».
# Замена строго символ в символ, поэтому смещения в варианте текста совпадают с оригиналом.
_CYR2LAT_CONF = {
    "А": "A", "а": "a", "В": "B", "Е": "E", "е": "e", "К": "K", "к": "k", "М": "M", "Н": "H",
    "О": "O", "о": "o", "Р": "P", "р": "p", "С": "C", "с": "c", "Т": "T", "У": "Y", "у": "y",
    "Х": "X", "х": "x", "І": "I", "і": "i", "Ј": "J", "ј": "j", "Ѕ": "S", "ѕ": "s",
}
_LAT2CYR_CONF = {v: k for k, v in _CYR2LAT_CONF.items()}
_WORD_RE = re.compile(r"\w+")


def _is_cyr(c: str) -> bool:
    return "CYRILLIC" in unicodedata.name(c, "")


def _is_lat(c: str) -> bool:
    return c.isascii() and c.isalpha()


def homoglyph_variants(text: str) -> list[str]:
    """Варианты текста, где слова со смесью латиницы и кириллицы приведены к одному письму.

    Возвращает [латинизированный, кириллизированный] или [], если смешанных слов нет.
    Длина каждого варианта равна длине исходного текста.
    """
    to_lat, to_cyr = list(text), list(text)
    mixed = False
    for m in _WORD_RE.finditer(text):
        w = m.group(0)
        if any(_is_cyr(c) for c in w) and any(_is_lat(c) for c in w):
            mixed = True
            for i, c in enumerate(w, m.start()):
                to_lat[i] = _CYR2LAT_CONF.get(c, c)
                to_cyr[i] = _LAT2CYR_CONF.get(c, c)
    return ["".join(to_lat), "".join(to_cyr)] if mixed else []


def normalize_apostrophes(text: str) -> str:
    return _APOS_RE.sub("'", text)


def cyr_to_lat(text: str) -> str:
    """Транслитерация узбекской кириллицы в латиницу. «е» в начале слова/после гласной -> ye."""
    out: list[str] = []
    prev = ""
    for ch in text:
        low = ch.lower()
        if low in _CYR2LAT:
            lat = _CYR2LAT[low]
            if low == "е" and (not prev.isalpha() or prev in _VOWELS_CYR or prev in "ъьЪЬ"):
                lat = "ye"
            if ch.isupper() and lat:
                lat = lat[0].upper() + lat[1:]
            out.append(lat)
        else:
            out.append(ch)
        prev = ch
    return "".join(out)


def detect_lang(text: str) -> str:
    """Грубая эвристика: uz_latn | uz_cyrl | ru | mixed | unknown."""
    cyr = sum(1 for c in text if "CYRILLIC" in unicodedata.name(c, ""))
    lat = sum(1 for c in text if c.isascii() and c.isalpha())
    if cyr + lat == 0:
        return "unknown"
    uz_cyrl = any(c in _UZ_CYRL_ONLY for c in text) or len(_UZ_CYRL_WORDS.findall(text)) >= 2
    uz_latn = (len(_UZ_LATN_MARKERS.findall(text)) >= 1 or "o'" in text or "g'" in text
               or len(_UZ_SUFFIXES.findall(text)) >= 2)
    ru = cyr > 0 and not uz_cyrl and (len(_RU_MARKERS.findall(text)) >= 1 or cyr >= 10)

    has_uz = uz_cyrl or (uz_latn and lat > 0)
    if has_uz and ru:
        return "mixed"
    if uz_cyrl:
        return "uz_cyrl"
    if uz_latn and lat >= cyr:
        return "uz_latn"
    if cyr > lat:
        return "ru"
    return "unknown"


@dataclass
class NormalizedText:
    original: str
    text: str  # апострофы нормализованы, узбекская кириллица переведена в латиницу
    lang: str
    # варианты original без смешения письма внутри слов (та же длина, что у original)
    variants: list[str] = field(default_factory=list)


def normalize(text: str) -> NormalizedText:
    t = unicodedata.normalize("NFC", text or "")
    t = normalize_apostrophes(t)
    t = re.sub(r"[ \t ]+", " ", t).strip()
    lang = detect_lang(t)
    norm = cyr_to_lat(t) if lang in ("uz_cyrl", "mixed") and any(c in _UZ_CYRL_ONLY for c in t) else t
    return NormalizedText(original=t, text=norm, lang=lang, variants=homoglyph_variants(t))
