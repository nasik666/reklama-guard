"""Проверка на реальных делах Комитета: находит ли система нарушения, по которым Комитет уже принял меры.

Набор: data/eval/committee_real.jsonl (собран вручную из дел канала t.me/RaqobatGovUz и новостей о делах).
  kind=quote      — дословная цитата из рекламы (иногда + бренд/продукт из описания дела, см. note)
  kind=described  — содержание рекламы со слов Комитета; подаётся как жалоба гражданина (source=complaint)
  external_check  — нарушение нельзя увидеть по тексту (фейковая акция, свойства товара): считаются отдельно

Метрики:
  found     — система отдала дело инспектору: статус «нарушение» или «на проверку»
  violation — статус «нарушение»
  category  — среди найденных категорий есть категория Комитета (expected)

Каждый разбор — вызов LLM (по умолчанию Opus): стоит денег. Пример:
    set -a; . ./.env; set +a
    python scripts/eval_real_cases.py --limit 30 --workers 4
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from reklama.costs import cost_usd  # noqa: E402
from reklama.pipeline import Analyzer  # noqa: E402

DATA = ROOT / "data" / "eval" / "committee_real.jsonl"
OUT = ROOT / "data" / "eval" / "committee_real_results.jsonl"


def run_one(an: Analyzer, case: dict) -> dict:
    t0 = time.time()
    res = an.analyze(case["text"], source="complaint" if case["kind"] == "described" else None)
    found = [v for v in res.violations if v.status != "clean" and v.category != "language_requirement"]
    cats = [v.category for v in found]
    return {
        "id": case["id"], "kind": case["kind"], "external_check": bool(case.get("external_check")),
        "advertiser": case["advertiser"], "expected": case["expected"],
        "status": res.status, "risk": res.risk_score, "is_ad": res.is_ad, "categories": cats,
        "found": res.status in ("violation", "review"), "violation": res.status == "violation",
        "category_hit": bool(set(cats) & set(case["expected"])),
        "summary": res.summary, "llm_model": res.llm_model, "usage": res.llm_usage,
        "cost_usd": cost_usd(res.llm_model, res.llm_usage), "errors": res.errors, "sec": round(time.time() - t0, 1),
    }


def report(rows: list[dict]) -> str:
    def line(name: str, part: list[dict]) -> str:
        if not part:
            return f"| {name} | 0 | — | — | — |"
        n = len(part)
        pct = lambda k: f"{sum(r[k] for r in part)}/{n} ({round(100 * sum(r[k] for r in part) / n)}%)"  # noqa: E731
        return f"| {name} | {n} | {pct('found')} | {pct('violation')} | {pct('category_hit')} |"

    quote = [r for r in rows if r["kind"] == "quote"]
    desc = [r for r in rows if r["kind"] == "described" and not r["external_check"]]
    ext = [r for r in rows if r["external_check"]]
    visible = quote + desc
    out = ["| Группа | Дел | Отдано инспектору | Статус «нарушение» | Категория совпала |", "|---|---|---|---|---|",
           line("Цитаты из рекламы", quote), line("Описания (как жалоба)", desc),
           line("**Видно по тексту — итого**", visible), line("Нужна внешняя проверка", ext)]
    costs = [r["cost_usd"] for r in rows if r["cost_usd"]]
    if costs:
        out.append(f"\nСтоимость: ${sum(costs):.2f} за {len(costs)} разборов, в среднем ${sum(costs) / len(costs):.3f}")
    missed = [r for r in visible if not r["found"]]
    if missed:
        out.append("\nПропущены (видно по тексту): " + "; ".join(f"{r['id']} {r['advertiser']} -> {r['status']}"
                                                              for r in missed))
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=30)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--report-only", action="store_true", help="только пересчитать отчёт по сохранённым результатам")
    a = ap.parse_args()
    if a.report_only:
        print(report([json.loads(x) for x in OUT.read_text().splitlines()]))
        return
    cases = [json.loads(x) for x in DATA.read_text().splitlines() if x.strip()][: a.limit]
    an = Analyzer(use_llm=True)
    if an.llm is None:
        sys.exit("LLM недоступна (нет ANTHROPIC_API_KEY?) — без неё проверка не имеет смысла")
    rows = [run_one(an, cases[0])]  # первый разбор отдельно: он записывает закон в кэш, остальные его читают
    print(f"{rows[0]['id']}: {rows[0]['status']} {rows[0]['categories']} ${rows[0]['cost_usd'] or 0:.3f}", flush=True)
    with ThreadPoolExecutor(a.workers) as ex:
        for r in ex.map(lambda c: run_one(an, c), cases[1:]):
            rows.append(r)
            print(f"{r['id']}: {r['status']} {r['categories']} ${r['cost_usd'] or 0:.3f}", flush=True)
    OUT.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
    print("\n" + report(rows))


if __name__ == "__main__":
    main()
