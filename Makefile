# On Windows without make, use: .\tasks.ps1 <target>
PY ?= .venv/Scripts/python

.PHONY: install dev test seed replay train capture-report

install:
	python -m venv .venv
	$(PY) -m pip install -r requirements.txt

dev:
	$(PY) -m uvicorn app.main:app --reload --port 8000

test:
	$(PY) -m pytest -q

seed:
	$(PY) scripts/seed_from_csv.py

replay:
	$(PY) scripts/replay_eval.py

train:
	$(PY) scripts/train_model.py

capture-report:
	$(PY) scripts/capture_report.py
