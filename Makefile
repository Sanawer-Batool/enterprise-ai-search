.PHONY: setup up init smoke reset down test test-integration itest acltest lint api ingest eval
setup:
	python3.11 -m venv .venv && . .venv/bin/activate && python -m pip install -e ".[dev,ml,eval]"
up:
	docker compose up -d --wait postgres minio qdrant
	python scripts/init_infra.py
init:
	python scripts/init_infra.py
smoke:
	python scripts/smoke.py
reset:   # DESTROYS all local data volumes
	docker compose down -v
down:
	docker compose down
test:
	pytest -m "not integration"
test-integration:
	pytest -m integration
itest:
	pytest -m integration tests/integration/test_update_delete.py -v
acltest:
	pytest -m integration tests/integration/test_acl_isolation.py -v
lint:
	ruff check src tests && ruff format --check src tests
api:
	uvicorn enterprise_search.api.main:app --reload --port 8000
ingest:
	python scripts/run_ingestion.py
eval:
	python scripts/run_eval.py --retriever dense
