.PHONY: install lint format test run run-regla eval notebook all zip

# Se usa "python -m <herramienta>" en vez de los .exe de .venv/Scripts: funciona igual en
# Linux/Mac y evita bloqueos de Windows Smart App Control sobre lanzadores sin firma.
PY := uv run python
BACKEND ?= claude-opus

install:
	uv sync

lint:
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .
	$(PY) -m mypy

format:
	$(PY) -m ruff format .
	$(PY) -m ruff check --fix .

test:
	$(PY) -m pytest

run:
	$(PY) -m triage run --backend $(BACKEND)

run-regla:
	$(PY) -m triage run --backend regla --out out/salida_regla.csv --audit audit/regla.jsonl

eval:
	$(PY) -m triage eval

notebook:
	$(PY) scripts/construir_notebook.py
	$(PY) scripts/ejecutar_notebook.py notebooks/demo.ipynb

all: lint test run eval notebook

zip:
	$(PY) scripts/empaquetar.py
