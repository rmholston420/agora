# Agora Makefile — required commands (spec §20.4).
# Targets become real as their tasks land; stubs must fail loudly, not silently pass.

BACKEND_DIR := backend
FRONTEND_DIR := frontend

.PHONY: check check-backend check-frontend test-backend test-fault e2e \
        migrate seed dev-api dev-worker dev-web verify-spec help

check: check-backend check-frontend

check-backend:
	cd $(BACKEND_DIR) && uv run ruff check . && uv run ruff format --check . && uv run mypy && env -u AGORA_LIVE -u AGORA_LIVE_DISPATCH -u AGORA_LIVE_AUTH uv run pytest

test-backend:
	cd $(BACKEND_DIR) && env -u AGORA_LIVE -u AGORA_LIVE_DISPATCH -u AGORA_LIVE_AUTH uv run pytest -m "not live_model and not live_net and not fault and not restore and not net_policy"

test-fault:
	cd $(BACKEND_DIR) && env -u AGORA_LIVE -u AGORA_LIVE_DISPATCH -u AGORA_LIVE_AUTH uv run pytest -m fault

e2e:
	cd e2e && pnpm test

check-frontend:
	cd $(FRONTEND_DIR) && pnpm lint && pnpm typecheck && pnpm test && pnpm build

migrate:
	cd $(BACKEND_DIR) && uv run alembic upgrade head

seed:
	cd $(BACKEND_DIR) && uv run python ../scripts/seed-dev.py

seed-app:
	cd $(BACKEND_DIR) && uv run python ../scripts/seed-app.py

dev-api:
	cd $(BACKEND_DIR) && uv run uvicorn agora.main:app --host 127.0.0.1 --port 8400

dev-worker:
	cd $(BACKEND_DIR) && uv run python -m agora.runtime.worker

dev-web:
	cd $(FRONTEND_DIR) && pnpm dev

verify-spec:
	./scripts/check-instructions.sh

# --- T8.2: packaged app stack (§20.3) -----------------------------------------
# Separate project (agora-app) from dev (agora-dev): disjoint ports/volumes/names.

app-token:
	@bash scripts/app-token.sh

app-up:
	docker compose -f deploy/compose.app.yaml up --build -d

app-down:
	docker compose -f deploy/compose.app.yaml down

test-restore:
	cd $(BACKEND_DIR) && env -u AGORA_LIVE -u AGORA_LIVE_DISPATCH -u AGORA_LIVE_AUTH uv run pytest -m restore -q

help:
	@echo "Targets: check check-backend check-frontend test-backend test-fault e2e migrate seed dev-api dev-worker dev-web verify-spec app-token app-up app-down test-restore"
