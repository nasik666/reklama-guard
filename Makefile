PY ?= python

install:
	$(PY) -m pip install -r requirements.txt

law:
	$(PY) scripts/build_law.py

train:
	$(PY) scripts/train.py --data data/seed.jsonl $(wildcard data/synthetic.jsonl) --cv 5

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

web:
	cd frontend && npm run dev

dashboard:
	streamlit run apps/dashboard.py

test:
	$(PY) -m pytest -q
