# Quiet AI and Quiet Hours MCP

## Inside the workspace

Open **Quiet AI** in a signed-in workspace. Use the expand control for a full-page conversation. Choose an account for a profile or history. Try “Why is this account excluded?”, “Summarize this audience”, “What worked?” or “Draft a campaign”. Current role and membership govern the answer. A support user can propose a hold, a sales user can protect an account and a privacy user can propose an opt-out. Review the proposed command in chat, then confirm it there. Review the actual account and action before accepting any suggestion.

Use Enter to send and Shift+Enter for a new line. Select an account once to ask follow-up questions about it. Choose Workspace overview to clear that selection. The snapshot while waiting reflects the current screen. Stop generating cancels the active turn. Before inference starts, it prevents the model request. During generation it cancels the model task and closes the outbound response stream. The stop request targets this user, workspace selection, role and request ID. A response already generated may finish saving. Closing the panel alone leaves the turn running. Tokens the provider already processed may still be charged. Use Copy answer to include the table in plain text. Wider tables stack into labeled records on narrow screens.

For an unambiguous action request the server publishes the proposed command type, role and revision to Meko, verifies the artifact through the analytics reader and records the trace. It skips model inference for that proposal. The actual mutation still requires review and confirmation. For questions a stateless model selects an allowed intent and writes short guidance using the versioned Quiet AI v3 prompt on Meko. It receives allowlisted topic words, tool, aggregate size, workflow status, up to four preceding intents and three same-revision topic summaries. With a selected account it may also receive a broad eligibility signal and whether visible history exists. It never gets a database connection. Facts and tables come from role-filtered AMP records. Treat the model’s guidance as a suggestion. Lists show up to 20 matching accounts and history includes up to eight recent events. You can approve a campaign or lesson yourself inside chat. Quiet AI cannot approve on your behalf or send messages. It does not answer arbitrary open-domain questions. User-entered prose is transient. AMP stores up to 40 topic summaries for 30 days and generated guidance per workspace, user and tool, with sealed account references, revision and Meko trace ID. Same-revision answers are reconstructed from current permissions. Deleted accounts are excluded. An in-flight answer becomes stale if the workspace changes.

## Ask or act

| Department | Ask Quiet AI | Commands you can review in chat |
| --- | --- | --- |
| Lifecycle | List eligible activation accounts by channel. What worked? Show draft messages. Explain the decision trail. | Draft a campaign, approve or withdraw a plan, export it, upload outcomes, approve or reject a pending lesson, withdraw a named active lesson |
| Operations | What columns are required in the CRM CSV? Show snapshot status. What is our contact policy? | Import CRM snapshot, set contact limit to 3, edit the policy form |
| Support | List urgent tickets. Show account history. | Place a support hold, resolve this hold |
| Sales | List protected accounts. Who owns this account? | Protect this account, release this account |
| Privacy | List opted out accounts. Show access log. | Opt out this account, delete account |

Ask one question or request one change at a time. Try "Count eligible activation accounts" followed by "Of those, how many prefer email?" Filters expire when the workspace revision changes. Use the account picker for follow-ups. A draft covers the eligible audience. Inspect the stage and message previews before approval. Import and outcome requests open file controls. Deletion requires typing the selected reference. All commands use the normal server checks, revision and idempotency key. A chat command has no special permission.

**Helpful** remembers a read interpretation for the same normalized question and account within your role. **Missed my question** removes that interpretation when another allowed source is available. Quiet AI can also recognize equivalent phrases such as "ticket history" and "ticket timeline" within the same scope. Conflicting feedback disables this generalization. Feedback expires with the conversation window. It cannot change the campaign policy, promote a lesson or authorize a write. Quiet AI re-reads the workspace, then checks its revision again. The source panel identifies the source, revision and Meko conversation. CSV field descriptions come from the server schema. Process guidance is curated. Model suggestions are not verified facts or new training data.

## Shared context

AMP holds pseudonymous profiles, changed import snapshots, holds, ownership changes, opt-outs and observed results with the actual message and channel. History begins with writes made after this upgrade. Historical CRM facts absent from imports cannot be recovered. Reading an account projects only fields granted to the current role. A single logical context combines those facts with policy and the indexed brand excerpt. Brand and restricted support material stay in separate Meko datapacks. Do not copy raw customer identifiers into shared knowledge, prompts or policy text.

Research, segmentation and channel selection share a brief with aggregate previous outcomes and approved positive and negative copy preferences. The copy agent generates two bounded variants per stage. The planner avoids repeating a previously unsuccessful identical message when an alternative is available. An approved lesson binds the tested wording, stage and winner to its Meko artifact. The next plan verifies retrieval before reuse. Channel preference and contact guards remain authoritative. The tests measure reuse, not causality. A copy screen can miss unsupported prose. Human review remains necessary.

## External clients

Start the official Python SDK stdio server from the repository root with `uv run python -m src.quiet_mcp`. Set the MCP host working directory to the checkout. Use a protected token provider, never a prompt or a checked-in configuration file.

| Environment | Meaning |
| --- | --- |
| QUIET_API_URL | FastAPI root including /api/v1. Defaults to http://127.0.0.1:8000/api/v1. Use HTTPS elsewhere. |
| QUIET_SESSION_FILE | Private file managed by a trusted sign-in helper containing only the current Clerk session JWT. Reread on every request. |
| QUIET_BEARER_TOKEN | Alternative short-lived session JWT. Provision fresh credentials on expiry. Never distribute a global operator token to teammates. |
| QUIET_WORKSPACE_ID | Optional explicit workspace membership. Set this for shared workspaces. |

Discover workspace_status, customer_context, audience, campaign_review, ask_quiet, start_campaign_job and job_status. Use the current revision and a unique request_id of at least eight characters. Keep it stable for a retry of the same command. Poll a job by ID. Check the workspace after timeouts. Do not blindly repeat submissions. A host with an expired Clerk token must refresh it. Choose local stdio or the hosted transport below.

The application enforces access on every request. Meko keys stay in the API process. A client with owner credentials still has the authority of that owner. Set up a separate limited membership for external automation. Approvals, exports, policy changes, member administration and erasure are deliberately outside the MCP tool set.

## Hosted MCP

Connect a Streamable HTTP client to `https://quiet-hours-api.onrender.com/mcp`. Use OAuth authorization code with PKCE and a client ID metadata document. Request the exact resource URL and scopes `openid offline_access`. This development instance supports client metadata documents, with dynamic registration disabled. Browser session JWTs, operator secrets and tokens for other audiences are rejected on this endpoint. Never paste credentials into a prompt.

For a desktop client with stdio support, run `node ui/scripts/mcp-oauth.mjs` from the project root. Open the authorization link printed on stderr, review the application and grant access. The callback listens only on 127.0.0.1 port 43871. Keep the terminal private. The bridge keeps tokens in process memory, refreshes within 60 seconds of expiry and retries a 401 once. Restart to sign in again after a grant expires or is revoked. Set QUIET_WORKSPACE_ID for a shared workspace, or send X-Quiet-Workspace from a native client. Each tool checks membership and role. Existing direct local Python stdio clients retain their separate API credentials.

From ui run `node --env-file=.env.local scripts/check-onboarding.mjs --confirm-live --hosted --quiet --mcp` with development Clerk credentials to verify hosted access and member denial.

## Verification

Use a dedicated Meko deployment with real credentials, AMP and the pinned manifest. These checks consume quota. Keep synthetic results separate from real campaigns.

1. Run `uv run python -m pytest` and `npm.cmd --prefix ui run build`.
2. Run `uv run python -m scripts.check_roles --confirm-live`. Start FastAPI against the printed namespace using `create_app(workspace_test_id=...)` on loopback port 8000.
3. After the workspace is stable, run `uv run python -m scripts.check_quiet --confirm-live`. The test intentionally submits a stale job. Use only the isolated fixture.
4. Start the UI on localhost and run `node --env-file=.env.local scripts/check-onboarding.mjs --confirm-live --quiet` from ui with Clerk development credentials. Temporary identities are removed. AMP test records remain.
5. Run `uv run python -m scripts.benchmark_memory --confirm-live` for the public dataset diagnostic. Only aggregate results are published to Meko.
