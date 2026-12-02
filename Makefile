PY ?= python

install:
	$(PY) -m pip install -r requirements.txt

law:
	$(PY) scripts/build_law.py

train:  # рабочая модель: seed + ФАС (data/external, см. scripts/import_fas.py) + синтетика
	$(PY) scripts/train.py --data data/seed.jsonl $(wildcard data/external/fas/fas_train.jsonl) data/synthetic_train.jsonl --val 0

synthetic:
	$(PY) scripts/gen_synthetic.py --per-cell 8 --out data/synthetic.jsonl

monitor:
	$(PY) scripts/monitor.py --input $(wildcard data/raw_telegram.jsonl) --limit 500

eval:
	$(PY) scripts/evaluate.py --data data/seed.jsonl --configs rules ml rules+ml

api:
	uvicorn apps.api:app --reload --port 8000

bot:
	$(PY) apps/bot.py

sources:  # стартовые 30 каналов мониторинга
	$(PY) scripts/seed_sources.py

web:
	cd frontend && npm run dev

dashboard:
	streamlit run apps/dashboard.py

test:
	$(PY) -m pytest -q
