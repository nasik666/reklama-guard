# Reklama Guard — AI-17: выявление недобросовестной рекламы

Хакатон *AI Competition & Consumer Protection Challenge 2026*, трек 04 **AI for Advertising Compliance**, челлендж **AI-17**.
Ташкент, 2–4 декабря 2026, 48 часов офлайн.

Система проверяет рекламу из Telegram, Instagram, Uzum, OLX и сайтов на узбекском (латиница и кириллица) и русском языках.
Она находит признаки нарушений **Закона РУз «О рекламе» (ЗРУ-776)** и для каждого признака показывает категорию,
статью закона, цитату-доказательство и уверенность.

## Архитектура

```
 текст / скриншот / пост
          │
          ▼
  [OCR: Claude vision] ──► нормализация (апострофы o‘/g‘, узб. кириллица → латиница, определение языка)
          │
          ├──► Слой 1. Правила     ~50 регулярок uz/ru, вес = примерная precision     → мгновенно, объяснимо
          ├──► Слой 2. ML          TF-IDF word+char → OneVsRest LogReg (или e5)        → мс, топ-слова как объяснение
          └──► Слой 3. AI-юрист    Claude + текст ЗРУ-776 в контексте (prompt cache)   → цитата + статья + объяснение
                                   получает сигналы слоёв 1–2 как подсказки (может их опровергнуть)
          │
          ▼
  слияние (noisy-OR; при наличии LLM её вердикт главный) → статус violation / review / clean
          │
          ├── REST API (FastAPI)   ├── Telegram-бот   ├── дашборд инспектора (Streamlit)   └── разметчик
```

**Почему три слоя.**
- Правила дают высокую precision на явных маркерах: «$», «kafolatlangan daromad», «1xBet».
- ML ловит перефразировки.
- LLM разбирает контекст. Например, «Лучший подарок» — это законная рекламная гипербола, а «Гарантированно вылечит» — нарушение.

**Слияние.** Если LLM отработала и не нашла нарушения в категории, правила и ML могут поднять эту категорию
максимум до «на проверку», но не до «нарушения». ML учитывается только при вероятности ≥ 0.6 (`FusionConfig.ml_min`),
пока модель обучена на десятках примеров. Картинка, которую не прочитали ни OCR, ни LLM, получает «на проверку»,
а не «чисто».

**Обход фильтров.** Слова со смесью латиницы и кириллицы («1хВеt», «кaзино») приводятся к одному письму
перед правилами. Цитата при этом указывает на исходный текст.

Без LLM система работает офлайн и бесплатно. Это подходит для пакетного мониторинга тысяч постов, а LLM включается только для тех, что попали в статусы `review` и `violation`.

**Объяснимость (XAI).** Для каждого нарушения система выдаёт:
- цитату с позицией в тексте (подсвечивается в дашборде);
- номер статьи закона;
- вклад каждого слоя в итоговую оценку;
- объяснение на русском или узбекском.

Если LLM приводит цитату, которой нет в тексте дословно, доверие к выводу снижается автоматически.

## Таксономия (по тексту ЗРУ-776 с lex.uz)

| id | Нарушение | Статьи |
|---|---|---|
| `misleading_claims` | Недостоверные / преувеличенные утверждения, «№1», «100% гарантия», искусственная срочность | 5, 16 |
| `unfair_comparison` | Сравнение без доказательств, дискредитация конкурентов | 16 |
| `state_endorsement` | «Одобрено Минздравом», госсимволика | 16 |
| `foreign_currency_price` | Цена в иностранной валюте ($, у.е., евро, рубли) | 16 |
| `hidden_terms` | Умалчивание существенных условий, «0%» без условий, сноски `*` | 16, 43 |
| `medical_claims` | Обещания излечения, «без побочных», «натуральное = безопасное», БАД как лекарство | 34, 35, 45 |
| `financial_guarantee` | Гарантия дохода, «$300 в день», пирамиды | 42, 43 |
| `gambling` | Казино, букмекеры, ставки | 46 |
| `alcohol_tobacco` | Алкоголь, табак, вейпы | 38–40 |
| `minors` | Призывы к детям («попроси маму купить») | 17 |
| `unmarked_advertising` | Скрытая реклама без пометки «Реклама» (блогеры, «обзоры»). Только AI-юрист | 18 |
| `infant_formula` | Заменители грудного молока (реклама запрещена) | 36 |
| `energy_drinks` | Энергетики без предупреждения, с обещанием успеха, для детей | 37 |
| `weapons` | Оружие, пиротехника, продукция военного назначения | 41 |
| `other_violation` | Любое другое нарушение ЗРУ-776 с указанием статьи (например, ст. 31). Только AI-юрист | любая |
| `language_requirement` | Нет текста на госязыке. Слабый сигнал, максимум статус «на проверку» | 6 |

> ⚠️ Статьи 5, 20 и 43 изменены Законом **ЗРУ-1187 от 10.11.2026**, а русский перевод на lex.uz ещё не обновлён.
> По новостям ([Spot](https://www.spot.uz/ru/2026/11/10/loan-advertisement-warning/)): реклама кредитов и микрозаймов
> должна содержать предупреждение о финансовых рисках не менее 10% площади или длительности, применяется с 11.02.2027.
> Это учтено в описании `hidden_terms`. Юристу команды нужно сверить статьи с узбекской версией: https://lex.uz/docs/6052633

## Быстрый старт

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env && export $(grep -v '^#' .env | xargs)   # ANTHROPIC_API_KEY для слоя LLM

python scripts/train.py --data data/seed.jsonl --cv 5           # обучить ML-слой → models/ml.joblib
python -m pytest -q                                              # 125 тестов

uvicorn apps.api:app --reload --port 8000                        # http://localhost:8000/docs
python scripts/monitor.py --input data/raw_telegram.jsonl --limit 500   # посты → SQLite → Haiku → Opus → кейсы
cd frontend && npm install && npm run dev                       # кабинет инспектора: http://localhost:5173 (нужен запущенный API)
streamlit run apps/dashboard.py                                  # дашборд (старый, на Streamlit)
TELEGRAM_BOT_TOKEN=... python apps/bot.py                        # бот: /complaint — жалоба → кейс инспектору, /check — самопроверка
```

Без ключа или с `REKLAMA_USE_LLM=0` работают только правила и ML.

```bash
curl -s localhost:8000/analyze -H 'content-type: application/json' \
  -d '{"text":"Kuniga 500 000 so'"'"'m ishlang! Sarmoyasiz, kafolatlangan daromad."}' | jq
```

## Данные

Формат JSONL: `{"id", "text", "labels": [...], "lang", "source"}`. Пустой `labels: []` означает чистую рекламу.

| Файл | Что это | Для чего |
|---|---|---|
| `data/seed.jsonl` | 69 примеров, написанных вручную (uz-latn / uz-cyrl / ru / mixed, 20 трудных негативов) | smoke-тесты, демо |
| `data/synthetic.jsonl` | генерируется `scripts/gen_synthetic.py` (Claude, с трудными негативами) | **только обучение** |
| `data/test.jsonl` | реальные посты: `collect_telegram.py`, затем разметка в `apps/labeler.py` | **только оценка** |

```bash
python scripts/gen_synthetic.py --per-cell 5 --out data/synthetic.jsonl       # сначала мало: проверить качество глазами
python scripts/collect_telegram.py --channels-file data/channels.txt --limit 200
streamlit run apps/labeler.py -- --input data/raw_telegram.jsonl --output data/test.jsonl
python scripts/train.py --data data/seed.jsonl data/synthetic.jsonl --val 0
python scripts/evaluate.py --data data/test.jsonl --configs rules ml rules+ml full --limit 100
```

`evaluate.py` сравнивает слои и пишет `reports/eval.md`: per-class P/R/F1, micro/macro-F1 и ad-level P/R (есть ли хоть одно нарушение).
Ошибки сохраняются в `reports/eval_errors.jsonl` для разбора.

**Текущие цифры честно не репрезентативны.**
- На seed-наборе правила дают micro-F1 0.98, но они подгонялись именно под эти примеры.
- ML в 5-fold CV на 69 примерах даёт micro-F1 0.21: по 4–10 примеров на класс слишком мало.

Реальные метрики будут только на `data/test.jsonl`. Цель — собрать 300–500 реальных постов.

## Настройки LLM

| Переменная | По умолчанию | Что делает |
|---|---|---|
| `REKLAMA_LLM_MODEL` | `claude-opus-5-5` | модель |
| `REKLAMA_LLM_EFFORT` | `medium` | `low` быстрее и дешевле; проверить на eval, держится ли качество |
| `REKLAMA_EXPLAIN_LANG` | `ru` | `uz` — объяснения на узбекском |
| `REKLAMA_TRIAGE_MODEL` | `claude-haiku-5-5` | модель отбора в мониторинге |
| `REKLAMA_TRIAGE_EFFORT` | `low` | effort для отбора |
| `REKLAMA_DB` | `data/reklama.db` | файл SQLite |

Как устроен вызов:
- Текст закона (~44k символов, **18 045 токенов** вместе с инструкцией) лежит в system-промпте с `cache_control`, поэтому повторные запросы читают его из кэша.
- Замер 2 декабря 2026 (по ценам из прайса, на 4 постах):

  | Модель | Время | Выход, токенов | ≈ цена поста при тёплом кэше | первый вызов (запись кэша) |
  |---|---|---|---|---|
  | Opus 5.5, effort medium | 6–7,5 с | ~380 | ~1,1 ¢ | ~10 ¢ |
  | Haiku 5.5, effort low | ~3 с | ~350 | ~0,02 ¢ | ~0,25 ¢ |

  Кэш живёт 5 минут и у каждой модели свой. Цифры по 4 запросам, не статистика.
- Ответ строго по JSON-схеме (structured outputs).
- Включён серверный fallback на случай отказа модели.
- Текст рекламы передаётся внутри `<ad>` как данные, а не инструкции (защита от prompt injection).

## Что сделать на хакатоне

**Первый час — спросить организаторов:**
- есть ли датасет, в каком формате и есть ли разметка;
- можно ли использовать внешние API (Claude) и есть ли интернет;
- есть ли GPU.

**Если датасет выдадут:**
1. Привести его к формату JSONL (`scripts/` + 20 строк pandas).
2. Сделать EDA: распределение классов, языков, длины текстов.
3. `train.py` + `evaluate.py`, сравнить слои и подобрать веса правил и пороги в `FusionConfig`.
4. Если классы в датасете не совпадают с `taxonomy.py`, сделать маппинг.

**Идеи для усиления:**
- `--encoder e5` (`pip install -r requirements-embeddings.txt`) на GPU;
- подбор порогов по классам на валидации;
- для ст. 18 — проверка пометки «Reklama» и «Реклама» в постах блогеров;
- для видео — Whisper, затем текстовый пайплайн;
- для мониторинга канала — `collect_telegram.py` по расписанию, затем `/analyze/batch`.

## Роли в команде (5 человек)

| Роль | Зона ответственности |
|---|---|
| ML (ты) | `reklama/ml.py`, `llm.py`, `pipeline.py`, eval и метрики |
| Data | сбор (`collect_telegram.py`), разметка (`labeler.py`), согласие разметчиков, синтетика |
| Backend | `apps/api.py`, бот, деплой (Docker), пакетный мониторинг |
| Frontend | `apps/dashboard.py` или полноценный веб-интерфейс поверх API |
| Сардор / юрист | сверка таксономии с законом (ЗРУ-1187!), питч, план внедрения в Комитет |

## Структура

```
reklama/   taxonomy · normalize · rules · ml · llm · law · pipeline · schema · data · entities · store · monitor · warning
apps/      api (FastAPI) · bot (aiogram) · dashboard · labeler (Streamlit) · format
frontend/  React + Vite: очередь кейсов · карточка · аналитика · связи · самопроверка (RU / UZ / ЎЗ)
scripts/   build_law · train · evaluate · gen_synthetic · collect_telegram · monitor
docs/      ARCHITECTURE · API · ROADMAP
law/       zru776_ru.json — 53 статьи ЗРУ-776 (lex.uz, обновить: python scripts/build_law.py)
data/      seed.jsonl
tests/     test_core.py
```
