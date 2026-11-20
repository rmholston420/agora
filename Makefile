# Agora Makefile — required commands (spec §20.4).
# Targets become real as their tasks land; stubs must fail loudly, not silently pass.

BACKEND_DIR := backend
FRONTEND_DIR := frontend

.PHONY: check check-backend check-frontend test-backend test-fault e2e \
        migrate seed dev-api dev-worker dev-web verify-spec help

check: check-backend check-frontend

check-backend:
	cd $(BACKEND_DIR) && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest

test-backend:
	cd $(BACKEND_DIR) && uv run pytest -m "not live_model and not live_net and not fault"

test-fault:
	cd $(BACKEND_DIR) && uv run pytest -m fault

e2e:
	cd e2e && pnpm test

check-frontend:
	cd $(FRONTEND_DIR) && pnpm lint && pnpm typecheck && pnpm test && pnpm build

migrate:
	cd $(BACKEND_DIR) && uv run alembic upgrade head

seed:
	cd $(BACKEND_DIR) && uv run python ../scripts/seed-dev.py

dev-api:
	cd $(BACKEND_DIR) && uv run uvicorn agora.main:app --host 127.0.0.1 --port 8400

dev-worker:
	cd $(BACKEND_DIR) && uv run python -m agora.runtime.worker

dev-web:
	cd $(FRONTEND_DIR) && pnpm dev

verify-spec:
	./scripts/check-instructions.sh

help:
	@echo "Targets: check check-backend check-frontend test-backend test-fault e2e migrate dev-api dev-worker dev-web verify-spec"
