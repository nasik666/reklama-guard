import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from reklama.llm import LLMResult, LLMViolation  # noqa: E402
from reklama.ml import MLClassifier  # noqa: E402
from reklama.normalize import cyr_to_lat, detect_lang, normalize  # noqa: E402
from reklama.pipeline import Analyzer  # noqa: E402
from reklama.rules import apply_rules, rule_scores  # noqa: E402

SEED = [json.loads(l) for l in (ROOT / "data" / "seed.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


# ---------- normalize ----------
@pytest.mark.parametrize("cyr,lat", [
    ("Энг яхши таклиф", "Eng yaxshi taklif"),
    ("Ўзбекистон", "O'zbekiston"),
    ("ғалаба", "g'alaba"),
    ("Ерталаб", "Yertalab"),
    ("Инвестициясиз", "Investitsiyasiz"),
])
def test_cyr_to_lat(cyr, lat):
    assert cyr_to_lat(cyr) == lat


def test_apostrophes_unified():
    assert normalize("Doʻkon gʻalaba o‘z").text == "Do'kon g'alaba o'z"


@pytest.mark.parametrize("ex", SEED, ids=lambda e: e["id"])
def test_detect_lang_seed(ex):
    assert detect_lang(normalize(ex["text"]).original) == ex["lang"]


# ---------- rules ----------
def cats(text, thr=0.3):
    return {k for k, v in rule_scores(apply_rules(normalize(text))).items() if v >= thr and k != "language_requirement"}


@pytest.mark.parametrize("text,expected", [
    ("Kuniga 500 000 so'm ishlang! Sarmoyasiz", "financial_guarantee"),
    ("Кунига 1 000 000 сўм даромад!", "financial_guarantee"),           # узб. кириллица через транслит
    ("iPhone — atigi 899$!", "foreign_currency_price"),
    ("Цена 120 у.е.", "foreign_currency_price"),
    ("Без побочных эффектов!", "medical_claims"),
    ("Parazitlardan 10 kunda qutuling!", "medical_claims"),
    ("Одобрено Минздравом", "state_endorsement"),
    ("Mostbet orqali sport stavka qiling", "gambling"),
    ("Elf Bar в наличии", "alcohol_tobacco"),
    ("Займ онлайн под 0% для новых клиентов", "hidden_terms"),
    ("Bolalar, ota-onangizdan yangi planshet olib berishini so'rang!", "minors"),
])
def test_rules_positive(text, expected):
    assert expected in cats(text)


@pytest.mark.parametrize("text", [
    "Stomatologiya klinikasi: tishlarni davolash. Litsenziya №0123. 150 000 so'mdan.",
    "Вклад: 18% годовых, срок 12 месяцев. Лицензия ЦБ №45.",
    "Курсы Python для детей, 600 000 сум в месяц.",
    "Ремонт квартир. Гарантия на работы 2 года по договору.",
    "Автокредит: ставка 24% годовых, первоначальный взнос 25%.",
    "Ingliz tili kurslari, oyiga 700 000 so'm.",
    "Продаю 5 рубашек, 100 000 сум",
])
def test_rules_hard_negatives(text):
    assert cats(text) == set()


def test_russian_only_is_weak_signal():
    hits = apply_rules(normalize("Новый ресторан открылся на Чиланзаре. Ждём вас!"))
    assert any(h.category == "language_requirement" for h in hits)


# ---------- pipeline (offline, LLM замокана) ----------
@pytest.fixture(scope="module")
def model_path(tmp_path_factory):
    m = MLClassifier.train([normalize(r["text"]).text for r in SEED], [r["labels"] for r in SEED])
    p = tmp_path_factory.mktemp("m") / "ml.joblib"
    m.save(p)
    return p


def test_pipeline_offline(model_path):
    an = Analyzer(ml_path=model_path, use_llm=False)
    res = an.analyze("Kuniga 500 000 so'm ishlang! Sarmoyasiz, kafolatlangan daromad.")
    assert res.status == "violation"
    assert res.violations[0].category == "financial_guarantee"
    assert any(e.source == "rules" for e in res.violations[0].evidence)
    assert 42 in res.violations[0].articles


def test_language_requirement_never_violation(model_path):
    an = Analyzer(ml_path=model_path, use_llm=False)
    res = an.analyze("Новый ресторан открылся на Чиланзаре. Ждём вас каждый день!")
    assert res.status == "clean"
    assert all(v.status != "violation" for v in res.violations)


def test_llm_can_overrule_puffery(model_path):
    """«Лучший подарок» — правило шумит, LLM не видит нарушения -> итог не violation."""
    an = Analyzer(ml_path=model_path, use_llm=False)
    an.llm = MagicMock()
    an.llm.analyze.return_value = LLMResult(violations=[], summary="Рекламная гипербола, без конкретных утверждений.")
    res = an.analyze("Лучший подарок на Новый год — сертификат в наш спа-салон!")
    assert "llm" in res.layers_used
    assert res.status != "violation"


def test_llm_evidence_and_hallucinated_quote(model_path):
    an = Analyzer(ml_path=model_path, use_llm=False)
    an.llm = MagicMock()
    an.llm.analyze.return_value = LLMResult(violations=[
        LLMViolation("medical_claims", "batamom xalos qiladi", "Обещание излечения (ст. 45)", [45], 0.9),
        LLMViolation("misleading_claims", "этой цитаты нет в тексте", "...", [16], 0.65),
    ])
    res = an.analyze("Bu malham bo'g'im og'rig'idan batamom xalos qiladi!")
    med = next(v for v in res.violations if v.category == "medical_claims")
    llm_ev = next(e for e in med.evidence if e.source == "llm")
    assert llm_ev.start is not None and res.text[llm_ev.start:llm_ev.end] == "batamom xalos qiladi"
    mis = next((v for v in res.violations if v.category == "misleading_claims"), None)
    assert mis is None or mis.layer_scores["llm"] < 0.65  # непроверяемая цитата -> доверие снижено


def test_llm_failure_degrades_gracefully(model_path):
    an = Analyzer(ml_path=model_path, use_llm=False)
    an.llm = MagicMock()
    an.llm.analyze.side_effect = RuntimeError("network down")
    res = an.analyze("Зарабатывай от 300$ в день без вложений!")
    assert "llm" in res.errors and res.status == "violation"


# ---------- P0-исправления (2 декабря) ----------
@pytest.mark.parametrize("text,expected", [
    ("1хВеt — лучшие коэффициенты!", "gambling"),          # х, В, е — кириллица внутри латинского бренда
    ("Играй в кaзино онлайн", "gambling"),                 # латинская «a» внутри русского слова
    ("Игровые автоматы онлайн, бонус новичкам", "gambling"),
    ("Фейерверки и петарды к Новому году — оптом!", "weapons"),
    ("Детская молочная смесь со скидкой", "infant_formula"),
    ("Энергетик Flash Up — заряд на весь день", "energy_drinks"),
])
def test_rules_new_positive(text, expected):
    assert expected in cats(text)


@pytest.mark.parametrize("text", [
    "Слот для SIM-карты, 2 слота памяти",
    "Bizning do'konda eng yaxshi narxlar! Yetkazib berish bepul.",
])
def test_rules_new_negative_no_violation(text):
    an = Analyzer(ml_path=None, use_llm=False)
    assert an.analyze(text).status != "violation"
    assert "gambling" not in cats(text)


def test_homoglyph_quote_points_to_original():
    res = Analyzer(ml_path=None, use_llm=False).analyze("Ставь в 1хВеt сегодня")
    gm = next(v for v in res.violations if v.category == "gambling")
    ev = next(e for e in gm.evidence if e.source == "rules")
    assert res.text[ev.start:ev.end] == ev.quote == "1хВеt"


def test_llm_veto_caps_strong_rules(model_path):
    """Правила уверены (0.9+), но LLM не нашла нарушения категории — максимум «на проверку»."""
    an = Analyzer(ml_path=model_path, use_llm=False)
    an.llm = MagicMock()
    an.llm.analyze.return_value = LLMResult(violations=[], summary="Это не реклама азартных игр.")
    res = an.analyze("Ставки на спорт запрещены в Узбекистане — новости. Казино закрыты.")
    assert res.status != "violation"


def test_image_without_llm_is_not_clean(model_path):
    an = Analyzer(ml_path=model_path, use_llm=False)
    res = an.analyze("", image=b"\x89PNG fake")
    assert res.status == "review" and "image" in res.errors


def test_llm_schema_allows_all_categories():
    from reklama.llm import OUTPUT_SCHEMA
    from reklama.taxonomy import CATEGORY_IDS
    enum = OUTPUT_SCHEMA["properties"]["violations"]["items"]["properties"]["category"]["enum"]
    assert set(enum) == set(CATEGORY_IDS)
    assert {"unmarked_advertising", "other_violation", "weapons"} <= set(enum)


# ---------- категории по практике Комитета ----------
def test_concert_without_phonogram_info_is_review():
    an = Analyzer(ml_path=None, use_llm=False)
    res = an.analyze("Konsert! 25 dekabr, Xalqlar do'stligi saroyi. Chiptalar kassada va iticket.uz da.")
    cp = next(v for v in res.violations if v.category == "concert_phonogram")
    assert cp.status == "review" and 44 in cp.articles
    ok = an.analyze("Konsert! 25 dekabr. Jonli ijro, fonogrammasiz. Chiptalar kassada.")
    assert all(v.category != "concert_phonogram" for v in ok.violations)


def test_new_building_is_review_only():
    an = Analyzer(ml_path=None, use_llm=False)
    res = an.analyze("ЖК «Bahor» — квартиры от застройщика, рассрочка на котловане, сдача дома в 2027 году")
    re_ = next(v for v in res.violations if v.category == "real_estate_registry")
    assert re_.status == "review"


def test_review_only_capped_even_with_confident_llm():
    an = Analyzer(ml_path=None, use_llm=False)
    an.llm = MagicMock()
    an.llm.analyze.return_value = LLMResult(violations=[
        LLMViolation("real_estate_registry", "от застройщика", "проверить реестр", [], 0.9)], is_ad=True, model="m")
    res = an.analyze("Квартиры от застройщика на котловане")
    assert res.status == "review"


def test_fix_mixed_script_in_uzbek_translation():
    from reklama.llm import fix_mixed_script
    assert fix_mixed_script("isitувchi paypoqlar «Варикоз Наски»") == "isituvchi paypoqlar «Варикоз Наски»"
