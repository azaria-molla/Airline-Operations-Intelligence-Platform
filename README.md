# Airline Operations Intelligence Platform

Operational Risk Intelligence System — detects emerging airline operational disruptions, identifies where their effects may spread, and produces explainable warnings for ops staff. See `GLOSSARY.md` and `docs/adr/` for the domain model and architectural decisions.

## Run the stack

```bash
docker compose up --build
```

Then:

- Web: <http://localhost:3000> (home), <http://localhost:3000/ops?run_id=…> (Ops Board)
- API: <http://localhost:8000/healthz>, <http://localhost:8000/greeting>, OpenAPI at `/docs`
- DB:  Postgres 16 on `localhost:5432` (user `aoi` / password `aoi` / database `aoi`)

The Next.js home page fetches `/greeting` from FastAPI server-side and renders the value.

### Load a scenario and view it

```bash
curl -sS -X POST http://localhost:8000/scenarios/load \
  -H 'content-type: application/json' \
  -d '{"scenario_name":"00-flights-only"}'
# → {"run_id":"…","loaded_flights":3,"loaded_events":0}

open "http://localhost:3000/ops?run_id=<run_id from above>"
```

Scenario YAML fixtures live in `scenarios/` at the repo root and are
mounted read-only into the API container by `docker-compose`.

## Local development

Prerequisites: Python 3.12, Node 20, pnpm 9, Docker.

```bash
# Python toolchain
cd api
pip install -e '.[dev]'

# Web toolchain
cd ../web
pnpm install
```

API integration tests run against a real Postgres (migrations are applied with `alembic upgrade head`, not `metadata.create_all`, so drift between `api/alembic/versions/` and `aoi.core.tables` is caught by `alembic check` in CI). Start one locally and export its URL before running checks:

```bash
docker compose up -d db
export AOI_DATABASE_URL=postgresql+psycopg://aoi:aoi@localhost:5432/aoi
```

Run every check at once from the repo root:

```bash
make check
```

That runs: `ruff check`, `ruff format --check`, `mypy --strict`, `import-linter`, `pytest` for the API, and `tsc --noEmit`, `eslint`, `vitest` for the web.

TypeScript types for API responses in `web/lib/api-types.ts` are generated from FastAPI's OpenAPI schema. Regenerate with:

```bash
make api-types
```

CI regenerates them and fails if the committed file differs.

## Modules

Three internal packages, with seams enforced by `import-linter` (see ADR 0002):

- `aoi.core` — shared operational core
- `aoi.flight_risk` — flight-risk module (must not import `aoi.baggage_risk`)
- `aoi.baggage_risk` — baggage-risk module (must not import `aoi.flight_risk`)

A runtime isolation test (`api/tests/isolation/`) verifies the flight-risk module loads with `aoi.baggage_risk` blocked from `sys.modules`.
