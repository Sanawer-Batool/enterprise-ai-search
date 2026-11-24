.PHONY: setup up down test lint api ingest eval
setup:
	python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev,ml,eval]"
up:
	docker compose up -d postgres minio qdrant
down:
	docker compose down
test:
	pytest -m "not integration"
test-integration:
	pytest -m integration
lint:
	ruff check src tests && ruff format --check src tests
api:
	uvicorn enterprise_search.api.main:app --reload --port 8000
ingest:
	python scripts/run_ingestion.py
eval:
	python scripts/run_eval.py
