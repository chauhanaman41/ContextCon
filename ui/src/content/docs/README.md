# Quiet Hours

[Quiet AI and the MCP server](docs/QUIET_AI.md) share workspace permissions, customer timelines and campaign tools.

ContextCon Challenge 04 · Agentic Marketing

[Quiet Hours workspace](docs/WORKSPACE.md) is a CRM planning tool for lifecycle, operations, support, sales and privacy teams. Sign in at `/tool` to open your workspace. Owners can use every tool and invite teammates with limited access. Import pseudonymous account data and export an approved plan for review. All in-app delivery remains synthetic.

The separate [experiment lab](ui/src/app/lab/page.tsx) is at `/lab`. The [historical results](reports/seed-101.json) at `/evidence` describe the previous integration. See the [audit](docs/BUILD_AUDIT.md) for the change in protocol.

## Meko Cloud is required

Read the [stage-by-stage Meko contract](docs/MEKO.md) first. Every campaign, experiment and historical view depends on Meko Cloud MCP and AMP. The application host runs the model client and deterministic logic. No local campaign mode exists.

## Start here

Read [AGENTS.md](AGENTS.md) for implementation order and acceptance tests. Keep local secrets in ignored `.env` (from [.env.example](.env.example)) and `ui/.env.local` (server-side proxy only — never `NEXT_PUBLIC_*`).

| Local command | Purpose |
| --- | --- |
| `uv sync --extra dev` | Install and lock Python 3.12+ dependencies |
| `uv run python -m unittest discover -v` | Run static scaffold and contract checks |
| `uv run pytest -v` | Run all local unit, adapter, simulation, and API tests |
| `uv run python -m scripts.day0_spike` | Dry-run readiness diagnostics (no live calls) |
| `uv run python -m scripts.seed_environment` | Dry-run seed diagnostics (no live calls) |
| `uv run python -m scripts.evaluate` | Preview the 200-scenario evaluation matrix without live calls |
| `uv run python -m scripts.reconcile` | No writes by default. See the [recovery drill](docs/BUILD_AUDIT.md#recovery-drill) for verified dispositions |
| `uv run uvicorn src.api.main:app --host 127.0.0.1 --port 8000` | Start FastAPI backend |
| `cd ui && npm install && npm run typecheck && npm run build` | Build Next.js + shadcn/ui frontend (`/`, `/docs`, `/tool`) |
| `cd ui && npm run start` | Serve built frontend with server-side proxy to API |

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
