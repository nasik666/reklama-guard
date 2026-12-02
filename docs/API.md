# API Reklama Guard

FastAPI, `uvicorn apps.api:app --port 8000`, интерактивная документация — http://localhost:8000/docs.
Авторизации нет: API рассчитан на демо на одном ноутбуке. Инспектор передаёт своё имя в поле `inspector`.

## Самопроверка (ничего не сохраняет, инспектору не видна)

| Метод | Путь | Что делает |
|---|---|---|
| POST | `/analyze` | `{"text", "source"?, "use_llm"?}` → `AnalysisResult` |
| POST | `/analyze/image` | multipart: `file`, `text`?, `use_llm`? → `AnalysisResult` (OCR через Claude) |
| POST | `/analyze/video` | multipart: `file` (mp4/mov/webm, до 50 МБ), `text`? — кадры смотрит AI-юрист, речь распознаёт Whisper |
| POST | `/analyze/batch` | список объявлений; с LLM не больше 50 за запрос |

`AnalysisResult`: `status` (violation / review / clean), `risk_score`, `violations[]` (категория, статьи, уверенность,
вклад слоёв, доказательства с позициями в тексте), `summary`, `is_ad`, `llm_model`, `errors`.

## Мониторинг

| Метод | Путь | Что делает |
|---|---|---|
| POST | `/posts` | загрузить посты `[{id, text, channel, url, date, views, source}]`, повторные id пропускаются |
| POST | `/monitor/run?limit=100&full_limit=` | обработать новые посты в фоне: Haiku → Opus → кейсы |
| GET | `/monitor/status` | идёт ли прогон, итог прошлого, сколько постов ждёт |

## Кабинет инспектора

| Метод | Путь | Что делает |
|---|---|---|
| GET | `/cases?state=new&category=&channel=&ai_status=&origin=&q=&limit=&offset=` | очередь по приоритету; `state=all` — все |
| GET | `/cases/{id}/media` | приложенная картинка или видео кейса (только из папок доказательств `data/complaints`, `data/tg_photos`) |
| GET | `/cases/{id}` | карточка: пост, полный анализ, версия модели и закона, контакты и где они ещё встречаются, та же реклама в других каналах, черновики, журнал |
| POST | `/cases/{id}/decision` | `{"action": "confirm"/"reject"/"expert"/"reopen", "inspector", "note"?, "categories"?}` |
| DELETE | `/cases/{id}` | `{"inspector", "reason": spam/inappropriate/duplicate/test/other}` — удалить кейс с постом и файлом; в журнале остаётся запись без содержимого |
| POST | `/cases/{id}/warning` | `{"lang": "uz"/"ru", "inspector"}` → черновик предупреждения (только для подтверждённых) |

Приоритет кейса = уверенность × штраф по ст. 47 (100/70/50/30 БРВ) + 3·log10(1+просмотры) + 10 × жалобы.

## Аналитика и связи

| Метод | Путь | Что делает |
|---|---|---|
| GET | `/stats` | посты, каналы, кейсы по состояниям, категориям, каналам и дням; доля подтверждённых инспектором |
| GET | `/links?min_channels=2` | телефоны, @юзернеймы, сайты из рекламы с кейсами в нескольких каналах |
| GET | `/links/{kind}/{value}` | все посты с этим контактом |

## Жалобы граждан

| Метод | Путь | Что делает |
|---|---|---|
| POST | `/complaints` | `{"text", "url"?}` → полный разбор, кейс с `origin=complaint`; повторная жалоба на тот же текст склеивается |
| POST | `/complaints/image` | multipart: `file`, `text`?, `url`?, `channel`? — фото сохраняется как доказательство |
| POST | `/complaints/video` | multipart: `file`, `text`?, `url`?, `channel`? — видео сохраняется как доказательство |

Любая жалоба создаёт кейс: если признаков нет — «на проверку» с низким приоритетом, инспектор смотрит вручную.

## Прочее

`GET /health` — какие слои включены и какие модели; `GET /categories` — таксономия со штрафом по ст. 47.
