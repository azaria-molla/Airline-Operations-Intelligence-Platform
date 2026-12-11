.PHONY: check api-check web-check api-types up down reset logs fmt

check: api-check web-check

api-types:
	cd api && python3 scripts/export_openapi.py > /tmp/aoi-openapi.json
	cd web && pnpm run gen:api-types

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
