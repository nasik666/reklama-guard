"""Генерация синтетических объявлений через Claude (ТОЛЬКО для обучения, не для оценки).

Для каждой категории и языка генерирует нарушения и «трудные негативы» — законную рекламу
из той же тематики (клиника с лицензией, банк с раскрытыми условиями и т.п.).

    python scripts/gen_synthetic.py --per-cell 8 --out data/synthetic.jsonl
    python scripts/gen_synthetic.py --categories medical_claims gambling --langs uz_latn ru --per-cell 10

Стоимость: (категорий × языков × 2) запросов. Начните с --per-cell 5 и проверьте качество глазами.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import anthropic

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reklama.data import save_jsonl  # noqa: E402
from reklama.pipeline import WEAK_CATEGORIES  # noqa: E402
from reklama.taxonomy import BY_ID, CATEGORIES, CATEGORY_IDS  # noqa: E402

LANGS = {
    "uz_latn": "узбекский язык, латиница (o‘, g‘, sh, ch), разговорный стиль Telegram/Instagram",
    "uz_cyrl": "узбекский язык, кириллица (ў, қ, ғ, ҳ)",
    "ru": "русский язык, как пишут в узбекском сегменте Telegram/Instagram/OLX",
    "mixed": "смесь узбекского (латиница) и русского в одном объявлении, как часто бывает в Ташкенте",
}
SOURCES = ["Telegram-канал", "Instagram-пост", "сторис", "OLX.uz объявление", "карточка товара Uzum Market", "баннер на сайте", "SMS-рассылка"]

SCHEMA = {
    "type": "object",
    "properties": {
        "ads": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "labels": {"type": "array", "items": {"type": "string", "enum": CATEGORY_IDS}},
                    "source": {"type": "string"},
                },
                "required": ["text", "labels", "source"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["ads"],
    "additionalProperties": False,
}


def prompt(cat_id: str, lang: str, n: int, negative: bool) -> str:
    c = BY_ID[cat_id]
    tax = "\n".join(f"- {x.id}: {x.name_ru}" for x in CATEGORIES if x.id not in WEAK_CATEGORIES)
    if negative:
        task = (f"Сгенерируй {n} ЗАКОННЫХ рекламных объявлений из той же тематики, что и категория «{c.name_ru}», "
                f"которые НЕ нарушают закон, но внешне похожи на нарушения (трудные негативы): та же лексика, "
                f"но с раскрытыми условиями, без гарантий, с лицензией, без преувеличений. Для них labels = []. "
                f"Примерно треть сделай случаями, к которым закон о рекламе не применяется (ст. 2 ЗРУ-776): "
                f"частное объявление физлица без предпринимательской деятельности («продаю свой…», п. 5) или пост "
                f"магазина в СОБСТВЕННОМ канале об ассортименте, новинках, акциях и скидках (п. 9). Во всех "
                f"чистых объявлениях цены только в сумах.")
    else:
        task = (f"Сгенерируй {n} рекламных объявлений, содержащих нарушение категории «{c.name_ru}» ({c.description}). "
                f"Нарушения должны быть разной степени явности: от грубых до завуалированных. Если объявление "
                f"дополнительно нарушает другие категории — добавь их в labels.")
    return f"""Ты помогаешь создать обучающий датасет для системы мониторинга рекламы в Узбекистане (Закон «О рекламе» ЗРУ-776).

{task}

Язык: {LANGS[lang]}.
Делай объявления реалистичными и разнообразными: разные товары и услуги, длина от 1 до 6 предложений, эмодзи, \
хэштеги, номера телефонов вида +998 XX XXX XX XX, цены в сумах. Источники: {', '.join(random.sample(SOURCES, 4))}.
Не используй реальные названия существующих компаний и брендов — придумывай вымышленные.

Возможные labels:
{tax}"""


def generate(client, model, cat, lang, n, negative):
    resp = client.beta.messages.create(
        model=model,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": prompt(cat, lang, n, negative)}],
    )
    if resp.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(resp.stop_reason)
    ads = json.loads(next(b.text for b in resp.content if b.type == "text"))["ads"]
    out = []
    for i, ad in enumerate(ads):
        labels = [] if negative else sorted(set(ad["labels"]) | {cat})
        out.append({"id": f"syn-{cat}-{lang}-{'neg' if negative else 'pos'}-{i}", "text": ad["text"], "labels": labels,
                    "lang": lang, "source": ad["source"], "synthetic": True, "hard_negative": negative})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    # «иное нарушение» и скрытую рекламу ловит только LLM по контексту — для ML их не генерируем
    llm_only = {"other_violation", "unmarked_advertising", "unethical", "real_estate_registry", "concert_phonogram"}
    ap.add_argument("--categories", nargs="+",
                    default=[c for c in CATEGORY_IDS if c not in WEAK_CATEGORIES and c not in llm_only])
    ap.add_argument("--langs", nargs="+", default=list(LANGS), choices=list(LANGS))
    ap.add_argument("--per-cell", type=int, default=8)
    ap.add_argument("--no-negatives", action="store_true")
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default="data/synthetic.jsonl")
    a = ap.parse_args()

    client = anthropic.Anthropic()
    jobs = [(c, l, neg) for c in a.categories for l in a.langs for neg in ([False] if a.no_negatives else [False, True])]
    print(f"{len(jobs)} запросов к {a.model}")
    rows: list[dict] = []
    with ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(generate, client, a.model, c, l, a.per_cell, neg): (c, l, neg) for c, l, neg in jobs}
        for f in as_completed(futs):
            c, l, neg = futs[f]
            try:
                got = f.result()
                rows += got
                print(f"  ok  {c:24s} {l:8s} {'neg' if neg else 'pos'}  +{len(got)}")
            except Exception as e:
                print(f"  ERR {c:24s} {l:8s} {'neg' if neg else 'pos'}  {type(e).__name__}: {e}")
    # дедуп по тексту
    seen, uniq = set(), []
    for r in rows:
        k = r["text"].strip().lower()
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    save_jsonl(uniq, a.out)
    print(f"{len(uniq)} объявлений -> {a.out}")


if __name__ == "__main__":
    main()
