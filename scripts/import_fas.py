"""Импорт датасета решений ФАС России по рекламе -> JSONL в формате проекта (только для обучения и оценки).

Источник: https://huggingface.co/datasets/slm-ct/fas_ad_practice_dataset (Yakunenko E., DOI 10.5281/zenodo.17599225),
лицензия CC BY-NC-SA 4.0: некоммерческое использование, с указанием авторства. Автор относит встраивание в
продукты и внутренние инструменты к коммерческому использованию — для пилота нужна отдельная лицензия.
Данные в репозиторий не коммитятся (data/external/ в .gitignore).

    curl -L -o data/external/fas/fas_ad_practice_dataset.csv \\
      https://huggingface.co/datasets/slm-ct/fas_ad_practice_dataset/resolve/main/fas_ad_practice_dataset.csv
    python scripts/import_fas.py --csv data/external/fas/fas_ad_practice_dataset.csv --out data/external/fas

Закон РФ и ЗРУ-776 различаются: переносятся только содержательные нарушения (Violation_Type=substance) из
пересекающихся категорий. Нарушения порядка размещения (звонки, SMS, наружка) и специфичные для РФ
требования (возрастная маркировка, ОРД) отбрасываются.
"""

from __future__ import annotations

import argparse
import collections
import json
import random
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from reklama.data import save_jsonl  # noqa: E402

# тематический тег ФАС (подстрока) -> категория ЗРУ-776
TAG_MAP = [
    ("некорректные_сравнения", "unfair_comparison"),
    ("недобросовестная_конкуренция", "unfair_comparison"),
    ("Недостоверность_", "misleading_claims"),
    ("запрет_умолчаний", "hidden_terms"),
    ("умолчание_условия", "hidden_terms"),
    ("шрифты_условия", "hidden_terms"),
    ("кредиты_дисклеймер", "hidden_terms"),
    ("ЛС_", "medical_claims"),
    ("лечебные_свойства", "medical_claims"),
    ("БАД", "medical_claims"),
    ("медицинск", "medical_claims"),
    ("табак", "alcohol_tobacco"),
    ("алкоголь", "alcohol_tobacco"),
    ("никотин", "alcohol_tobacco"),
    ("азарт", "gambling"),
    ("букмекер", "gambling"),
    ("игр_основ", "gambling"),
    ("непристойн", "other_violation"),
    ("оскорбит", "other_violation"),
    ("несовершеннолет", "minors"),
    ("дет", "minors"),
]
# статья 38-ФЗ -> категория (если тегов нет или они не распознаны)
ART_MAP = {"21": "alcohol_tobacco", "24": "medical_claims", "25": "medical_claims", "27": "gambling"}
TOBACCO_ART7 = re.compile(r"п\.\s*8\s*ст\.\s*7")


def map_labels(tags: str, provisions: str) -> set[str]:
    out = {cat for t in (x.strip() for x in tags.split(",")) if t for key, cat in TAG_MAP if key in t}
    for art in re.findall(r"ст\.\s*(\d+)\b", provisions):
        if art in ART_MAP:
            out.add(ART_MAP[art])
    if TOBACCO_ART7.search(provisions):
        out.add("alcohol_tobacco")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", default="data/external/fas")
    ap.add_argument("--test", type=float, default=0.2, help="доля для оценки (не для обучения)")
    ap.add_argument("--min-len", type=int, default=20)
    a = ap.parse_args()

    df = pd.read_csv(a.csv, sep=";", encoding="utf-8-sig", dtype=str).fillna("")
    df = df[(df.Violation_Type == "substance") & (df.violation_found == "да")]
    rows, unmapped = [], 0
    for r in df.itertuples():
        text = re.sub(r"<…>|<\.\.\.>", " ", r.ad_content_cited).strip(" «»\"")
        if len(text) < a.min_len:
            continue
        labels = map_labels(r.thematic_tags, r.legal_provisions)
        if not labels:
            unmapped += 1
            continue
        rows.append({"id": f"fas-{r.docId}", "text": text, "labels": sorted(labels), "lang": "ru",
                     "source": f"fas:{r.ad_platform[:60]}", "date": r.document_date, "url": r.FASbd_link})
    random.Random(42).shuffle(rows)
    n_test = int(len(rows) * a.test)
    out = Path(a.out)
    save_jsonl(rows[n_test:], out / "fas_train.jsonl")
    save_jsonl(rows[:n_test], out / "fas_test.jsonl")
    cnt = collections.Counter(l for r in rows for l in r["labels"])
    print(f"{len(rows)} примеров (не сопоставлено: {unmapped}) -> train {len(rows) - n_test}, test {n_test}")
    print("по категориям:", dict(cnt.most_common()))


if __name__ == "__main__":
    main()
