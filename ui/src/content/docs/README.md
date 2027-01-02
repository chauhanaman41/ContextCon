# Quiet Hours

**Campaigns that know when to reach out and when to wait.**

A customer has an urgent support ticket. Marketing is about to send a promotion. Quiet Hours puts the promotion on hold, shows the team why, and keeps that decision visible to the next campaign.

[**Watch the 3-minute demo**](https://quiet-hours-self.vercel.app/demo/watch.html) · [Open the workspace](https://quiet-hours-self.vercel.app/tool) · [Try practice mode](https://quiet-hours-self.vercel.app/practice) · [Read the guides](https://quiet-hours-self.vercel.app/docs)

[![Watch Quiet Hours in action. The dashboard shows why a win-back email is on hold.](/demo/cover.jpg)](https://quiet-hours-self.vercel.app/demo/watch.html)

**03:00 · 1080p · English narration · 11 chapters**

[Download MP4 (34 MB)](https://quiet-hours-self.vercel.app/demo/Quiet-Hours.mp4) · [Captions](/demo/Quiet-Hours.srt) · [Transcript](https://github.com/chauhanaman41/ContextCon/blob/master/docs/DEMO_TRANSCRIPT.md)

**New in the workspace** &nbsp; [15 commands in Quiet AI](https://github.com/chauhanaman41/ContextCon/blob/master/docs/QUIET_AI.md) · [How Meko shapes targeting](https://github.com/chauhanaman41/ContextCon/blob/master/docs/WORKSPACE.md) · [Paired synthetic results and limitations](https://github.com/chauhanaman41/ContextCon/blob/master/docs/BUILD_AUDIT.md)

## Follow one customer through two campaigns

The walkthrough starts with **88 synthetic accounts**. Four are on hold for different reasons. Ask Quiet AI about `AC103` and it identifies the urgent ticket. The account stays out of the draft while the team reviews recommendations for the other 84.

| Jump to | What to look for |
| --- | --- |
| [00:08 · Onboarding](https://quiet-hours-self.vercel.app/demo/watch.html?t=8) | Take the guided tour, choose display preferences and open the owner's workspace. |
| [00:18 · Shared context](https://quiet-hours-self.vercel.app/demo/watch.html?t=18) | Set a seven-day contact limit, choose channels, add an approved brand passage and import a CRM snapshot. |
| [00:44 · Access controls](https://quiet-hours-self.vercel.app/demo/watch.html?t=44) | Compare support holds, sales protection and consent across three team views. |
| [01:01 · Quiet AI](https://quiet-hours-self.vercel.app/demo/watch.html?t=61) | Explain a hold and ask a follow-up about the same account's history. |
| [01:19 · Cycle one](https://quiet-hours-self.vercel.app/demo/watch.html?t=79) | Review messages by segment, inspect each agent's decision and approve a CSV export. |
| [01:57 · Results](https://quiet-hours-self.vercel.app/demo/watch.html?t=117) | Compare two activation messages and approve a lesson for future campaigns. |
| [02:18 · Cycle two](https://quiet-hours-self.vercel.app/demo/watch.html?t=138) | Refresh the snapshot and check that the copy agent retrieved the approved lesson. |
| [02:40 · MCP](https://quiet-hours-self.vercel.app/demo/watch.html?t=160) | Connect an external assistant and inspect the fields returned to a support user. |

### What changed in cycle two?

| Activation segment | Variant 1 | Variant 2 | Decision |
| --- | ---: | ---: | --- |
| First campaign | 31 of 41 converted | 8 of 40 converted | A reviewer approved variant 1. |
| Second campaign | 26 of 81 converted | No assignments | The copy agent reused variant 1 for all 81 accounts. |

The second decision trail records the retrieved lesson. **These outcomes are simulated.** They demonstrate that an approved lesson changed the plan. With no comparison group in cycle two, the figures cannot establish conversion lift. No customer messages were sent.

## How Meko connects the team

Quiet Hours uses Meko Cloud for operational context, knowledge, memory and traces. FastAPI applies the contact rules and coordinates the agents. A stateless model proposes choices within the supplied options.

| Objective | Implementation |
| --- | --- |
| **Unify customer context** | Meko AMP stores account references, contact activity, preferences, holds and outcomes. Research verifies the approved passage against the brand knowledge base before planning. |
| **Coordinate agents** | Research selects an objective, segmentation prioritizes a lifecycle group, the channel agent reviews preferences and copy prepares messages. The decision trail links choices to Meko artifacts. |
| **Learn from results** | Analytics records observed outcomes. A reviewer can approve or withdraw a preference. The next plan retrieves the promoted lesson from Meko and verifies its evidence before reuse. |
| **Govern context** | Brand, campaign operations and raw tickets use separate datapacks. Specialist credentials restrict agent access. Workspace membership controls the tools and fields a person or connected assistant can use. |

The [Meko contract](https://github.com/chauhanaman41/ContextCon/blob/master/docs/MEKO.md) describes the cloud boundary. The [workspace guide](https://github.com/chauhanaman41/ContextCon/blob/master/docs/WORKSPACE.md) covers eligibility, import formats, retention and lesson review.

## Work in the dashboard

Sign in at [`/tool`](https://quiet-hours-self.vercel.app/tool). A new owner starts with **Contact policy**. The workspace then opens the next step based on saved progress. Owners invite teammates to specific areas. Members see their assigned tools on desktop and mobile.

| Team | What they can do |
| --- | --- |
| Lifecycle and CRM | Review the audience, build plans, inspect decisions, approve exports and review lessons. |
| Marketing operations | Set contact limits, channels and brand rules. Import fresh account activity. |
| Customer success and support | Place or resolve urgent ticket holds. |
| Sales and partnerships | Protect accounts from automated outreach or release them for review. |
| Privacy and compliance | Honor opt-outs and deletion requests, and inspect access records. |

**Try it with sample data.** Use [the brand kit](https://github.com/chauhanaman41/ContextCon/blob/master/data/synthetic/brand.md) and [eight-account CSV](https://github.com/chauhanaman41/ContextCon/blob/master/data/synthetic/contacts.csv) to explore the workflow. The filmed run adds 80 activation accounts to make variant review possible. A lesson requires at least 30 observations per variant and non-overlapping 95% Wilson intervals before human approval.

### Quiet AI

Select **Quiet AI**, choose `AC103` and ask “Why is this account excluded?” Then ask “What happened previously?” The chat keeps the account selected, streams the reply, shows the decision source and supports a full-page view. Ask to place a hold, upload outcomes or approve a plan. Review the details and confirm in chat. Rate an answer to help Quiet AI choose a source next time. It checks current records again.

**Stop generating** prevents inference during setup or cancels the active model request and its retries. A stopped partial answer stays out of history. The provider may still charge for tokens already processed.

### Connect an external assistant

Use the hosted **Model Context Protocol (MCP)** server at `https://quiet-hours-api.onrender.com/mcp` with Streamable HTTP and OAuth authorization code flow with PKCE. For a desktop client that supports stdio, configure it to launch the included bridge from the repository root.

```sh
node ui/scripts/mcp-oauth.mjs
```

The bridge signs in through the browser and refreshes tokens automatically. Give automation a limited workspace membership. Keep Meko credentials on the backend.

| Purpose | Tools |
| --- | --- |
| Inspect permitted data | `workspace_status`, `customer_context`, `audience` |
| Ask questions and review decisions | `ask_quiet`, `campaign_review` |
| Start work and follow progress | `start_campaign_job`, `job_status` |

Plan approval, export, policy changes, membership administration and erasure stay in the workspace. See [Quiet AI and MCP setup](https://github.com/chauhanaman41/ContextCon/blob/master/docs/QUIET_AI.md) for client settings, scopes and retry behavior.

## Run locally

Use Python 3.12, uv, Node.js and npm. Public pages and practice mode work without a live campaign. Running a campaign requires a verified Meko Cloud deployment, AMP, specialist credentials and a configured model provider.

1. Read [the Meko setup contract](https://github.com/chauhanaman41/ContextCon/blob/master/docs/MEKO.md) and [workspace setup](https://github.com/chauhanaman41/ContextCon/blob/master/docs/WORKSPACE.md#connect-a-workspace). Apply the workspace and membership migrations to the intended AMP environment.
2. Create a private `.env` from [`.env.example`](https://github.com/chauhanaman41/ContextCon/blob/master/.env.example). Configure `ui/.env.local` for Clerk and the API proxy. Only the Clerk publishable key belongs in a public environment variable. Keep secrets out of source control.
3. Install dependencies and start FastAPI from the repository root.

```sh
uv sync --extra dev
npm --prefix ui ci
uv run uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

In a second terminal, run `npm --prefix ui run dev` and open [localhost:3000/tool](http://localhost:3000/tool).

### Verify the build

```sh
uv run pytest tests/unit tests/test_meko_contract.py tests/test_scaffold.py
npm --prefix ui run build
npm --prefix ui run typecheck
```

The [build audit](https://github.com/chauhanaman41/ContextCon/blob/master/docs/BUILD_AUDIT.md) records 136 passing local tests, live desktop and mobile checks, both campaign cycles, MCP authorization, cancellation and measured latency. It also documents a separate synthetic inference with an unresolved usage receipt. Live checks consume quota and require a dedicated test workspace.

**Deployment status** · Next.js on Vercel, FastAPI on Render, Clerk development authentication and Meko Cloud. The application prepares reviewed exports. It does not send outbound campaigns. Use synthetic data for the hosted demonstration.

## Project references

| Area | Links |
| --- | --- |
| Implementation | [Coding handoff](https://github.com/chauhanaman41/ContextCon/blob/master/AGENTS.md) · [Architecture](https://github.com/chauhanaman41/ContextCon/blob/master/docs/ARCHITECTURE.md) · [Technical design](https://github.com/chauhanaman41/ContextCon/blob/master/docs/TDD.md) · [Decisions](https://github.com/chauhanaman41/ContextCon/blob/master/docs/DECISIONS.md) |
| Contracts | [Bid proposal](https://github.com/chauhanaman41/ContextCon/blob/master/contracts/bid_schema.json) · [Learning record](https://github.com/chauhanaman41/ContextCon/blob/master/contracts/learning_schema.json) · [SQL schema](https://github.com/chauhanaman41/ContextCon/blob/master/db/migrations/001_core.sql) |
| Experiments | [Requirements and E1–E4](https://github.com/chauhanaman41/ContextCon/blob/master/docs/PRD.md) · [Experiment lab](https://quiet-hours-self.vercel.app/lab) · [Historical seed 101](https://github.com/chauhanaman41/ContextCon/blob/master/reports/seed-101.json) · [Review history](https://github.com/chauhanaman41/ContextCon/blob/master/docs/REVIEW_HISTORY.md) |

Built for **ContextCon · Challenge 04 · Campaigns That Know the Customer**. The narrated walkthrough was created with [Brag](https://github.com/latent-spaces/brag), Hyperframes and Kokoro.
