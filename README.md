# Quiet Hours

ContextCon Challenge 04 · Agentic Marketing

Quiet Hours coordinates four marketing agents competing for a customer's weekly attention budget. A fifth agent studies treatment outcomes and proposes lessons for human review. Deterministic services select at most one marketing message per customer per cycle, recheck policy before simulated delivery and trace each decision.

**Implementation status.** The Python backend, domain contracts, Meko Cloud MCP adapter, AMP PostgreSQL router, deterministic services, five-agent workflows, simulation/bootstrap engine, CLI scripts, and Next.js + shadcn/ui frontend (`/`, `/docs`, `/tool`) are built and locally verified. Live Meko Cloud MCP checks (`SPK-01..SPK-10`), AMP provisioning, model discovery, seeding, and the 20-seed evaluation await explicit operator confirmation.

## Meko Cloud is required

Read the [stage-by-stage Meko contract](docs/MEKO.md) first. Every campaign, experiment and historical view depends on Meko Cloud MCP and AMP. The application host runs the model client and deterministic logic. No local campaign mode exists.

## Start here

Read [AGENTS.md](AGENTS.md) for implementation order and acceptance tests. Keep local secrets in ignored `.env` (from [.env.example](.env.example)) and `ui/.env.local` (server-side proxy only — never `NEXT_PUBLIC_*`).

| Local command | Purpose |
| --- | --- |
| `uv sync --extra dev` | Install and lock Python 3.12+ dependencies |
| `uv run python -m unittest discover -v` | Run static scaffold and contract checks |
| `uv run pytest -v` | Run all local unit, adapter, simulation, and API tests |
| `uv run python scripts/day0_spike.py` | Dry-run readiness diagnostics (no live calls) |
| `uv run python scripts/seed_environment.py` | Dry-run seed diagnostics (no live calls) |
| `uv run python scripts/evaluate.py` | Dry-run 20-seed quota preflight (no live calls) |
| `uv run uvicorn src.api.main:app --host 127.0.0.1 --port 8000` | Start FastAPI backend |
| `cd ui && npm install && npm run typecheck && npm run build` | Build Next.js + shadcn/ui frontend (`/`, `/docs`, `/tool`) |
| `cd ui && npm run start -- --port 3000` | Serve built frontend with server-side proxy to API |

Live execution requires `--confirm-live` on the CLI scripts and passing `SPK-01..SPK-10` on Meko Cloud. See [database setup](docs/TDD.md) for SQL role and schema routing.

| Question | Authoritative source |
| --- | --- |
| What ships in P0 and how is success measured? | [Requirements and E1–E4](docs/PRD.md) |
| Which identities, adapters and screens are needed? | [Architecture and deployment tests](docs/ARCHITECTURE.md) |
| How are decisions, privacy and experiments implemented? | [Technical design](docs/TDD.md) |
| Which fields are valid? | [Bid proposal](contracts/bid_schema.json), [lesson record](contracts/learning_schema.json), [SQL storage](db/migrations/001_core.sql) |
| Why were these trade-offs chosen? | [Decisions](docs/DECISIONS.md) and [historical reviews](docs/REVIEW_HISTORY.md) |
| How should the demo run? | [Three-minute storyboard](docs/DEMO.md) |

## Judging evidence to collect

Meko usage (30%) requires redacted deployment checks, trace-linked artifacts and promoted knowledge retrieval. Impact (25%) uses treatment learning lift and separate campaign lift. Execution (20%) covers permissions, fail-closed dispatch and deterministic tests. Innovation (15%) covers attention allocation, typed grounding and revocation. Presentation (10%) uses the six-tab dashboard and a provenance-labelled replay.

Label all generated outcomes [Simulated]. The grounding gate covers declared claims only. Revocation controls retrieval of tracked operational knowledge. It cannot remove model training data or guarantee remote physical deletion.
