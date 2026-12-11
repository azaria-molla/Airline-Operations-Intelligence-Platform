.PHONY: check api-check web-check api-types up down reset logs fmt

# Intermediate JSON the Python exporter writes and the TS generator reads.
# Kept in one place so the two call sites can't drift.
OPENAPI_JSON := $(abspath api/build/openapi.json)

check: api-check web-check

api-types:
	mkdir -p "$$(dirname '$(OPENAPI_JSON)')"
	cd api && python3 scripts/export_openapi.py > '$(OPENAPI_JSON)'
	cd web && pnpm exec openapi-typescript '$(OPENAPI_JSON)' -o lib/api-types.ts

api-check:
	cd api && ruff check . \
		&& ruff format --check . \
		&& mypy --strict src \
		&& lint-imports \
		&& pytest -q

web-check:
	cd web && pnpm install --prefer-offline --frozen-lockfile \
		&& pnpm typecheck \
		&& pnpm lint \
		&& pnpm test

up:
	docker compose up --build

down:
	docker compose down

reset:
	docker compose down -v

logs:
	docker compose logs -f

fmt:
	cd api && ruff format . && ruff check --fix .
