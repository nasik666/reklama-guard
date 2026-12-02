"""Скачать и распарсить Закон РУз «О рекламе» (ЗРУ-776) с lex.uz -> law/zru776_ru.json.

    python scripts/build_law.py                  # скачать с lex.uz
    python scripts/build_law.py --html law.html  # из сохранённой страницы
"""

from __future__ import annotations

import argparse
import html as html_mod
import json
import re
from pathlib import Path

URL = "https://lex.uz/ru/docs/6052633"
OUT = Path(__file__).resolve().parent.parent / "law" / "zru776_ru.json"

NOISE = re.compile(r"^(Предложения по документу|Прослушать аудио|Получить ссылку из элемента документа|См\.|предыдущую|редакцию\.|Комментарий LexUz)\s*$")


def html_to_text(raw: str) -> str:
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", raw, flags=re.S)
    t = html_mod.unescape(re.sub(r"<[^>]+>", "\n", t))
    return re.sub(r"\n\s*\n+", "\n", t)


def clean(s: str) -> str:
    s = re.sub(r"^(Глава \d+\..*|ГЛАВА.*)$", "", s, flags=re.M)
    s = re.sub(r"\[\s*\n(?:ОКОЗ|ТСЗ):.*?\]", "", s, flags=re.S)
    lines = [l.strip() for l in s.split("\n")]
    s = "\n".join(l for l in lines if l and not NOISE.match(l))
    s = re.sub(r"\n(?=[^\n]{0,40}\n)", " ", s)  # склеить обрывки строк вокруг ссылок
    s = re.sub(r"[ \t]+", " ", s)
    cut = s.find("Президент Республики Узбекистан")
    return (s[:cut] if cut > 0 else s).strip()


def parse(text: str) -> list[dict]:
    ms = list(re.finditer(r"^Статья (\d+)\. (.*)$", text, flags=re.M))
    first = [i for i, m in enumerate(ms) if m.group(1) == "1"]
    body = ms[first[-1]:]  # первое вхождение — оглавление
    arts = []
    for i, m in enumerate(body):
        end = body[i + 1].start() if i + 1 < len(body) else len(text)
        arts.append({"article": int(m.group(1)), "title": m.group(2).strip(), "text": clean(text[m.end():end])})
    return arts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", help="локальный HTML вместо скачивания")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    if a.html:
        raw = Path(a.html).read_text(encoding="utf-8", errors="ignore")
    else:
        import httpx

        raw = httpx.get(URL, headers={"User-Agent": "Mozilla/5.0"}, follow_redirects=True, timeout=60).text
    arts = parse(html_to_text(raw))
    Path(a.out).write_text(json.dumps(arts, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(arts)} статей, {sum(len(x['text']) for x in arts)} символов -> {a.out}")


if __name__ == "__main__":
    main()
