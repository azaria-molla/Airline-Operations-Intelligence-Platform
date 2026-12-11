.PHONY: check api-check web-check api-types up down reset logs fmt

# Intermediate JSON the Python exporter writes and the TS generator reads.
# Each recipe refers to the shared file through a fixed path relative to
# its own working directory, so the absolute checkout path is never
# interpolated into a shell word — quirky characters in the path (spaces,
# apostrophes, …) cannot break the recipe.
check: api-check web-check

api-types:
	mkdir -p api/build
	cd api && python3 scripts/export_openapi.py > build/openapi.json
	cd web && pnpm exec openapi-typescript ../api/build/openapi.json -o lib/api-types.ts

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
