"""Слой 1: правила и лексиконы (uz-latn / ru; uz-cyrl покрывается через транслитерацию).

Каждое правило имеет вес = примерная precision. Веса — стартовые, подбирайте на размеченных данных
(scripts/evaluate.py --layers rules показывает, какие правила шумят).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .normalize import NormalizedText

F = re.IGNORECASE | re.UNICODE


@dataclass
class Rule:
    id: str
    category: str
    pattern: str
    weight: float
    note: str = ""
    regex: re.Pattern = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.regex = re.compile(self.pattern, F)


@dataclass
class RuleHit:
    rule_id: str
    category: str
    weight: float
    quote: str
    start: int
    end: int
    in_text: str  # original | normalized
    note: str


_MONEY = r"\$?\s?\d[\d\s.,]*\s?(?:\$|usd|dollar\w*|долл\w*|сум\w*|so'm|ming|млн|mln)?"

RULES: list[Rule] = [
    # ---------- misleading_claims (ст. 5, 16) ----------
    Rule("mc_ru_best", "misleading_claims", r"\b(?:сам(?:ый|ая|ое|ые)\s+)?лучш(?:ий|ая|ее|ие|его|ую)\b", 0.40, "превосходная степень"),
    Rule("mc_no1", "misleading_claims", r"(?:№|#)\s?1\b|\bномер\s+(?:1|один)\b|\b(?:1|bir)\s?-?\s?raqamli\b", 0.55, "«№1» без подтверждения"),
    Rule("mc_ru_most", "misleading_claims", r"\bсам(?:ый|ая|ое|ые|ых)\s+(?:дешев|дешёв|низк|выгодн|качественн|эффективн|быстр|надежн|надёжн|крут)\w*", 0.55, "превосходная степень"),
    Rule("mc_uz_best", "misleading_claims", r"\beng\s+(?:yaxshi|arzon|sifatli|zo'r|ishonchli|tez|kuchli|samarali|foydali|past)\w*", 0.40, "превосходная степень"),
    Rule("mc_100_guarantee", "misleading_claims", r"\b100\s?%\s*(?:гарант\w*|результат\w*|эффект\w*|kafolat\w*|natija\w*|samara\w*)", 0.75, "100% гарантия"),
    Rule("mc_ru_guarantee", "misleading_claims", r"\bгарантир\w*\s+(?:результат|эффект|успех|выигрыш)\w*", 0.65, "гарантия результата"),
    Rule("mc_uz_guarantee", "misleading_claims", r"\b(?:kafolatlangan\s+(?:natija|samara|yutuq)\w*|(?:natija|samara)\w*\s+kafolat\w*)", 0.65, "гарантия результата"),
    Rule("mc_no_risk", "misleading_claims", r"\bбез\s+(?:какого-либо\s+|всякого\s+)?риска\b|\b(?:xatarsiz|tavakkalsiz|risksiz)\b", 0.50, "«без риска»"),
    Rule("mc_forever", "misleading_claims", r"\bнавсегда\b|\bumrbod\b|\bbir\s+umrga\b", 0.30, "«навсегда»"),
    Rule("mc_urgency", "misleading_claims", r"\bтолько\s+сегодня\b|\bосталось\s+(?:всего\s+)?\d+\s*(?:шт|штук|мест)\w*|\bfaqat\s+bugun\b|\bshoshiling\b|\b\d+\s*(?:ta|dona)\s+qoldi\b", 0.30, "искусственная срочность"),
    Rule("mc_huge_discount", "misleading_claims", r"(?:-|минус\s?)?\b(?:[89]\d)\s?%\s*(?:скидк\w*|chegirma\w*)|\b(?:скидк\w*|chegirma\w*)\s+(?:до\s+)?(?:[89]\d)\s?%", 0.35, "аномально большая скидка (см. также AI-12)"),
    # ---------- unfair_comparison (ст. 16) ----------
    Rule("uc_ru_competitors", "unfair_comparison", r"\bв\s+отличие\s+от\s+(?:конкурент|други|остальн)\w*|\bлучше,?\s+(?:чем\s+)?(?:у\s+)?(?:конкурент|други|остальн)\w*", 0.55, "сравнение с конкурентами"),
    Rule("uc_ru_discredit", "unfair_comparison", r"\b(?:конкурент|други[ех]\s+(?:магазин|компани|продав))\w*\s+(?:\w+\s+)?(?:обманыва|врут|завышают|продают\s+подделк|наживаются)\w*", 0.70, "дискредитация конкурентов"),
    Rule("uc_uz", "unfair_comparison", r"\b(?:raqobatchi|boshqa\s+(?:do'kon|kompaniya|firma|sotuvchi))\w*\s+(?:\w+\s+)?(?:aldaydi|aldashadi|aldaydilar|qalbaki|soxta)\w*|\b(?:raqobatchi\w*|boshqa\w*)dan\s+(?:ancha\s+)?(?:yaxshi|arzon|ustun)\w*", 0.55, "сравнение/дискредитация"),
    # ---------- state_endorsement (ст. 16) ----------
    Rule("se_ru", "state_endorsement", r"\b(?:одобрен|рекомендован|утвержд[её]н|поддержан)\w*\s+(?:\w+\s+)?(?:минздрав\w*|министерств\w*|правительств\w*|государств\w*|президент\w*|хокимият\w*)", 0.80, "«одобрено госорганами»"),
    Rule("se_uz", "state_endorsement", r"\b(?:sog'liqni\s+saqlash\s+vazirligi|vazirlik|davlat|hukumat|prezident|hokimiyat)\w*\s+(?:tomonidan\s+)?(?:tasdiqla|ma'qulla|tavsiya)\w*", 0.80, "«одобрено госорганами»"),
    # ---------- foreign_currency_price (ст. 16) ----------
    Rule("fx_symbol_before", "foreign_currency_price", r"(?:\$|€|usd\b)\s?\d[\d\s.,]*", 0.80, "цена в валюте"),
    Rule("fx_after", "foreign_currency_price", r"\b\d[\d\s.,]*\s?(?:\$|€|usd\b|у\.\s?е\.|долл(?:\.|ар\w*)|dollar\w*|евро\b|eur\b|руб(?:\.|л\w*|\b)|rubl\w*)", 0.75, "цена в валюте"),
    # ---------- hidden_terms (ст. 16, 43) ----------
    Rule("ht_asterisk", "hidden_terms", r"(?:^|\s)\*{1,3}\s*(?:подробност|услови|акция\s+действует|не\s+является\s+офертой|batafsil|shartlar|aksiya)\w*", 0.40, "сноска со звёздочкой"),
    Rule("ht_ru_details", "hidden_terms", r"\b(?:подробности|условия)\s+(?:уточняйте|у\s+менеджер\w*|по\s+телефону|в\s+директ|в\s+лс)\b", 0.35, "условия не раскрыты"),
    Rule("ht_uz_details", "hidden_terms", r"\b(?:batafsil|shartlar)\w*\s+(?:ma'lumot\s+)?(?:operator|menejer|telefon|direkt|lichka)\w*", 0.30, "условия не раскрыты"),
    Rule("ht_ru_credit", "hidden_terms", r"\b(?:кредит|рассрочк|займ)\w*\s+(?:\w+\s+)?(?:без\s+(?:процентов|переплат|справок)|под\s+0\s?%)|\bбез\s+первоначального\s+взноса\b", 0.50, "кредит «0%» без условий"),
    Rule("ht_uz_credit", "hidden_terms", r"\b(?:foizsiz|0\s?%)\s+(?:kredit|nasiya|muddatli\s+to'lov)\w*|\b(?:kredit|nasiya)\w*\s+foizsiz\b|\bboshlang'ich\s+to'lovsiz\b", 0.50, "кредит «0%» без условий"),
    # ---------- medical_claims (ст. 34, 35, 45) ----------
    Rule("md_ru_cure", "medical_claims", r"\b(?:вылеч|излеч|исцел)\w*", 0.65, "обещание излечения"),
    Rule("md_ru_treats", "medical_claims", r"\bлечит\b|\bлечебн\w+\s+свойств\w*", 0.55, "лечебные свойства"),
    Rule("md_no_side", "medical_claims", r"\bбез\s+побочн\w*|\bnojo'ya\s+ta'sir\w*\s*(?:siz|yo'q)\b", 0.70, "«без побочных эффектов»"),
    Rule("md_ru_get_rid", "medical_claims", r"\bизбав\w*\s+(?:\w+\s+)?от\s+(?:диабет|гипертон|давлени|простатит|паразит|рак|онколог|грибк|сустав|боли|ожирени|лишн\w+\s+вес|морщин)\w*", 0.70, "«избавит от болезни»"),
    Rule("md_weight", "medical_claims", r"\b(?:похуде\w*|сбрось\w*)\s+(?:на\s+)?\d+\s*кг|\b\d+\s*kg\s+(?:ozing|ozasiz|vazn\s+yo'qot|ozdir)\w*", 0.60, "обещание похудения"),
    Rule("md_natural_safe", "medical_claims", r"\bнатуральн\w*\s*(?:,|и|-|—)?\s*(?:значит\s+)?(?:безопасн|безвредн)\w*|\btabiiy\s*(?:,|va|-)?\s*(?:xavfsiz|zararsiz)\b", 0.60, "«натуральное = безопасное» (ст. 45)"),
    Rule("md_doctors", "medical_claims", r"\bврач\w*\s+(?:\w+\s+)?(?:рекоменду|советую|одобря)\w*|\bshifokor\w*\s+(?:\w+\s+)?tavsiya\w*", 0.50, "рекомендации врачей"),
    Rule("md_uz_cure", "medical_claims", r"\b(?:butunlay|batamom|abadiy|tamomila)\s+(?:xalos|tuzal|davola|qutul)\w*", 0.70, "обещание излечения"),
    Rule("md_uz_disease", "medical_claims", r"\b(?:diabet|qandli\s+diabet|gipertoniya|bosim|prostatit|parazit|saraton|bo'g'im|ortiqcha\s+vazn|gijja)\w*\s+(?:\w+\s+){0,3}(?:xalos|qutul|davola|tuzat)\w*", 0.65, "лечение заболевания"),
    Rule("md_uz_heal", "medical_claims", r"\b(?:shifobaxsh|davolovchi\s+xususiyat)\w*|\bdavolaydi\b", 0.50, "лечебные свойства"),
    Rule("md_bad", "medical_claims", r"\bбад\b|\bбиодобавк\w*|\bbiologik\s+faol\s+qo'shimcha\w*", 0.25, "БАД (проверить предупреждение «не является лекарством»)"),
    # ---------- financial_guarantee (ст. 42, 43) ----------
    Rule("fg_ru_guaranteed", "financial_guarantee", r"\bгарантированн\w+\s+(?:доход|прибыл|процент|выплат|заработ)\w*", 0.80, "гарантированный доход"),
    Rule("fg_ru_per_day", "financial_guarantee", r"\b(?:заработ\w*|зарабатыва\w*|получа\w*|доход)\s+(?:от\s+)?" + _MONEY + r"\s*(?:в|за)\s+(?:день|сутки|неделю|месяц)\b", 0.70, "размер ожидаемого дохода"),
    Rule("fg_ru_passive", "financial_guarantee", r"\bпассивн\w+\s+доход\w*|\bбез\s+вложений\b|\bудво\w+\s+(?:\w+\s+)?(?:деньги|капитал|вклад|депозит)", 0.60, "пассивный доход / без вложений"),
    Rule("fg_pct_month", "financial_guarantee", r"\b\d{1,3}\s?%\s+(?:в\s+(?:месяц|день|неделю)|ежемесячно|ежедневно|oyiga|kuniga|haftasiga)\b|\b(?:oyiga|kuniga)\s+\d{1,3}\s?%", 0.65, "процент доходности"),
    Rule("fg_uz_per_day", "financial_guarantee", r"\b(?:kuniga|oyiga|haftasiga)\s+" + _MONEY + r"\s*(?:gacha\s+)?(?:ishlang|ishlab\s+oling|daromad|topasiz|topish|ishlaysiz)\w*", 0.70, "размер ожидаемого дохода"),
    Rule("fg_uz_passive", "financial_guarantee", r"\b(?:passiv|kafolatlangan)\s+daromad\w*|\b(?:sarmoyasiz|investitsiyasiz)\b|\bpulingizni\s+(?:ikki|2)\s+(?:barobar|marta)", 0.70, "гарантированный/пассивный доход"),
    Rule("fg_crypto", "financial_guarantee", r"\b(?:forex|форекс|трейдинг\w*|trading|крипт\w*|kripto\w*|bitcoin|биткоин\w*|usdt|p2p)\b", 0.25, "крипто/форекс (проверить лицензию)"),
    # ---------- gambling (ст. 46) ----------
    Rule("gm_brands", "gambling", r"\b(?:казино|casino|kazino|букмекер\w*|bukmeker\w*|1x\s?bet|melbet|mostbet|pin-?up|betwinner|1win|джекпот|jackpot|рулетк\w*|ruletka|фриспин\w*|free\s?spin\w*)\b", 0.80, "азартные игры"),
    Rule("gm_bets", "gambling", r"\bставк\w*\s+на\s+(?:спорт|матч|футбол|игр)\w*|\bsport\s*(?:ga)?\s+stavka\w*|\bstavka\s+(?:qiling|qo'ying|qilib)\b", 0.70, "ставки"),
    Rule("gm_slots", "gambling", r"\bслот-?машин\w*|\bигров\w+\s+(?:автомат|слот)\w*|\bслот\w*\s+(?:онлайн|на\s+деньги|казино)\b|\bslot\w*\s+(?:o'yin\w*|onlayn|online)\b|\bo'yin\s+avtomat\w*", 0.70, "слоты / игровые автоматы"),
    # ---------- alcohol_tobacco (ст. 38-40) ----------
    Rule("at_alcohol", "alcohol_tobacco", r"\b(?:водк\w*|виски|коньяк\w*|ликёр\w*|ликер\w*|алкогол\w*|шампанск\w*|aroq\w*|konyak\w*|viski|alkogol\w*|vodka)\b", 0.75, "алкоголь"),
    Rule("at_beer_wine", "alcohol_tobacco", r"\b(?:пиво|пива|вино|вина\s+(?:красн|бел|сух)\w*|pivo|vino)\b", 0.45, "пиво/вино (ст. 39 — ограничения)"),
    Rule("at_tobacco", "alcohol_tobacco", r"\b(?:сигарет\w*|sigaret\w*|табак\w*|tamaki|кальян\w*|kalyan\w*|вейп\w*|vape\w*|veyp\w*|электронн\w+\s+сигарет\w*|elektron\s+sigaret\w*|iqos|heets|снюс|snus|насвай|nasvoy|elf\s?bar|hqd|pod-?систем\w*)\b", 0.75, "табак/никотин"),
    # ---------- infant_formula (ст. 36) ----------
    Rule("if_formula", "infant_formula", r"\bзаменител\w+\s+грудного\s+молока|\bдетск\w+\s+(?:молочн\w+\s+)?смес\w*|\bсмес\w*\s+для\s+(?:новорожд|младен|грудн)\w*|\bona\s+suti\s+o'rnini\s+bosuvchi\w*|\bbolalar\s+(?:sut\s+)?aralashma\w*", 0.65, "заменители грудного молока (ст. 36 — реклама запрещена)"),
    # ---------- energy_drinks (ст. 37) ----------
    Rule("ed_energy", "energy_drinks", r"\bэнергетик\w*|\bэнергетическ\w+\s+напит\w*|\benergetik\w*|\benergetik\s+ichimlik\w*|\bred\s?bull\b|\badrenaline\s+rush\b|\bflash\s?up\b|\bmonster\s+energy\b", 0.35, "энергетик: проверить предупреждение и запреты ст. 37"),
    # ---------- weapons (ст. 41) ----------
    Rule("wp_pyro", "weapons", r"\bпиротехник\w*|\bфейерверк\w*|\bпетард\w*|\bбенгальск\w+\s+огн\w*|\bpirotexnika\w*|\bfeyerverk\w*|\bpetarda\w*|\bmushak(?:bozlik)?\w*", 0.65, "пиротехника (ст. 41 — реклама запрещена)"),
    Rule("wp_arms", "weapons", r"\b(?:травматическ|пневматическ|огнестрельн|газов)\w*\s+(?:пистолет|оружи|ружь|револьвер)\w*|\b(?:купить|продам|продаю|в\s+наличии)\s+(?:\w+\s+)?(?:оружи|пистолет|патрон|карабин)\w*|\bqurol\w*\s+(?:sotiladi|sotamiz|sotuvda)|\bo'q-dori\w*", 0.60, "оружие (ст. 41)"),
    # ---------- real_estate_registry (ПҚ-4732) ----------
    Rule("re_newbuild", "real_estate_registry", r"\bновостро\w*|\bжил\w*\s+комплекс\w*|\bЖК\s|\bкотлован\w*|\bсдача\s+дома|\bот\s+застройщик\w*|"
         r"\bturar[- ]joy\s+majmua\w*|\byangi\s+(?:qurilayotgan|qurilgan)\s+(?:uy|bino)\w*|\bqurilish\s+kompaniya\w*|\bquruvchi\w*\s+(?:kompaniya|firma)\w*|\bkotlovan\w*", 0.35,
         "новостройка: проверить включение застройщика в реестр долевого строительства (ПҚ-4732)"),
    # ---------- minors (ст. 17) ----------
    Rule("mn_ru", "minors", r"\b(?:дети|ребята|детишки|малыши),?\s+(?:\w+\s+){0,2}(?:попросите|скажите|уговорите)\s+(?:\w+\s+)?(?:родител|маму|папу|бабушк)\w*|\bпопроси\s+(?:маму|папу|родителей)\b", 0.70, "призыв к детям"),
    Rule("mn_uz", "minors", r"\b(?:onang|otang|ota-onang|ota-onangiz|onangiz|dadang|dadangiz)\w*\s*(?:dan)?\s+(?:\w+\s+){0,3}(?:so'ra|olib\s+berishini|sotib\s+olishini)\w*", 0.70, "призыв к детям"),
]


_CONCERT = re.compile(r"\b(?:концерт\w*|konsert\w*|шоу-программ\w*|show\b|tour\b|гастрол\w*)", F)
_TICKETS = re.compile(r"\b(?:билет\w*|chipta\w*|bilet\w*|ticket\w*|kassa\w*|касс\w*|iticket|\d{1,2}\s*(?:dekabr|yanvar|fevral|mart|aprel|may|iyun|iyul|avgust|sentabr|oktabr|noyabr|декабр|январ|феврал|март|апрел|ма[йя]|июн|июл|август|сентябр|октябр|ноябр)\w*)", F)
_PHONOGRAM_INFO = re.compile(r"фонограм\w*|fonogramma\w*|живо\w*\s+(?:исполнени|звук|вокал)\w*|live\b|jonli\s+ijro\w*", F)


def _concert_without_phonogram_info(nt: NormalizedText) -> RuleHit | None:
    """Ст. 44: реклама концерта должна сообщать о фонограмме. Правило на отсутствие информации — регуляркой не выразить."""
    m = _CONCERT.search(nt.original)
    if m and _TICKETS.search(nt.original) and not _PHONOGRAM_INFO.search(nt.original):
        return RuleHit("cp_no_info", "concert_phonogram", 0.45, m.group(0), m.start(), m.end(), "original",
                       "реклама концерта без информации «живое исполнение / фонограмма» (ст. 44)")
    return None


def _iter_texts(nt: NormalizedText):
    """(in_text, текст для поиска). Варианты без гомоглифов имеют ту же длину, что original,
    поэтому их совпадения отмечаются как найденные в original и подсвечиваются в исходном тексте."""
    yield "original", nt.original
    for v in nt.variants:
        yield "original", v
    if nt.text != nt.original:
        yield "normalized", nt.text


def apply_rules(nt: NormalizedText, rules: list[Rule] | None = None) -> list[RuleHit]:
    hits: list[RuleHit] = []
    seen: set[tuple[str, str]] = set()
    for in_text, text in _iter_texts(nt):
        for rule in rules or RULES:
            for m in rule.regex.finditer(text):
                # для вариантов цитату берём из исходного текста по тем же смещениям
                src = nt.original if in_text == "original" else text
                quote = src[m.start():m.end()].strip()
                key = (rule.id, quote.lower())
                if not quote or key in seen:
                    continue
                seen.add(key)
                hits.append(RuleHit(rule.id, rule.category, rule.weight, quote, m.start(), m.end(), in_text, rule.note))
    concert = _concert_without_phonogram_info(nt)
    if concert is not None:
        hits.append(concert)
    if nt.lang == "ru":
        hits.append(RuleHit("lang_ru_only", "language_requirement", 0.35, "", 0, 0, "original",
                            "текст только на русском — нет дубля на государственном языке (ст. 6)"))
    return hits


def rule_scores(hits: list[RuleHit]) -> dict[str, float]:
    """Noisy-OR по всем срабатываниям категории: 1 - Π(1 - w)."""
    acc: dict[str, float] = {}
    for h in hits:
        acc[h.category] = 1 - (1 - acc.get(h.category, 0.0)) * (1 - h.weight)
    return {k: min(v, 0.95) for k, v in acc.items()}
