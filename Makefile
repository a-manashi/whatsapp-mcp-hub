.PHONY: help install dev up down restart logs status migrate migration test test-backend test-frontend lint format typecheck smoke clean destroy-data

PYTHON ?= py -3.12

help:
	@echo "See README.md for setup and each target."
install:
	$(PYTHON) -m pip install -r requirements.lock
	$(PYTHON) -m pip install --no-deps -e .
	cd apps/web && npm install
dev:
	docker compose up --build
up:
	docker compose up -d --build
down:
	docker compose down
restart:
	docker compose restart
logs:
	docker compose logs -f
status:
	docker compose ps
migrate:
	$(PYTHON) -m alembic upgrade head
migration:
	$(PYTHON) -m alembic revision --autogenerate -m "change"
test:
	$(PYTHON) -m pytest
	cd apps/web && npm test
test-backend:
	$(PYTHON) -m pytest
test-frontend:
	cd apps/web && npm test
lint:
	$(PYTHON) -m ruff check .
	cd apps/web && npm run lint
format:
	$(PYTHON) -m ruff format .
	cd apps/web && npx prettier --write "src/**/*.{ts,tsx,css}"
typecheck:
	$(PYTHON) -m mypy packages/backend
	cd apps/web && npm run typecheck
smoke:
	$(PYTHON) infrastructure/scripts/smoke_test.py
clean:
	docker compose down
destroy-data:
	@echo "WARNING: This deletes persistent local database and Redis volumes."
	docker compose down -v
