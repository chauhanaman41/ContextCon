# Quiet Hours workspace guide

Quiet Hours helps one organization review customer contact decisions. The CRM workspace at /tool uses imported account references, seven-day activity and observed results. The experiment lab at /lab uses synthetic customers. Neither sends customer messages.

## What carries into the next campaign

Use [Quiet AI](QUIET_AI.md) for role-specific questions or to review and confirm workspace actions in chat. Keep customer names, ticket text and personal data out of imports and questions. Account references must contain letters and numbers. Keep casing consistent across imports.

Segmentation and channel agents search the operations datapack with separate credentials. They verify the exact digest of a promoted context entry and retrieve a scoped artifact with sorted, pseudonymous profiles. Profiles contain stage, preference, capped seven-day contact count, up to four recorded preferences and up to six prior channel/outcome pairs. No CRM key or stable join token is included. Small totals are suppressed in the searchable description. Only aggregates reach the planning model. AMP retains the join to each reference.

The copy agent verifies the active lesson and its source artifact. Recomputed Wilson bounds determine which approved stage takes priority. An eligible account that did not convert after seeing the winning message waits seven days before receiving the same copy again. Look for **Repeat cooldown** and the targeting trace. Preference, opt-out, ticket, ownership and contact rules still apply. Withdrawing a lesson invalidates the plan. Deletion removes local history, blocks the reference and invalidates all active workspace lessons. External exports and prior de-identified artifacts have separate retention.

The browser resubmits a pending background job with the same key every two minutes while polling. The server checks a keyed payload digest and an AMP session lock. An interrupted worker can be replaced without storing a CSV in job metadata. If the browser has closed, inspect state and reconcile ambiguous remote writes before restarting. There is no always-on recovery daemon.

## Monitoring and retention

Owners can open [Service status](https://quiet-hours-self.vercel.app/status) for the default workspace. While the page is visible it refreshes each minute. The server meters workspace model operations as they complete. Only receipts created after this release carry the workspace marker. The view covers the last 24 hours, plus the last hour of plan quota. Open jobs over 15 minutes are flagged for review. Provider billing remains authoritative. Estimates use [Google standard text prices](https://aistudio.google.com/docs/pricing) for Gemini 3.5 Flash-Lite at USD 0.30 per million input tokens and USD 2.50 per million output tokens. Other models are listed as unpriced. Missing usage is counted separately for recorded calls. An unresolved operation without a receipt has no attributable token estimate.

Chat reads expire after 30 days or 40 turns per person, department and workspace, whichever comes first. A startup and hourly AMP sweep while the API is awake prunes expired conversation entries in batches of 200, clears expired Quiet AI model responses from acknowledged inference receipts, masks invite emails 30 days past expiry and removes rate events older than 24 hours. Inspect the last successful sweep on the status page. Database audit events, tombstones, usage counts, pending writes and active CRM records are excluded. Account deletion also purges matching chat references for current and former teammates. The app cannot erase downstream exports or guarantee removal from provider backups.

## Connect a workspace

1. Start with a dedicated, verified Meko deployment following [the Meko contract](MEKO.md). For an existing deployment, apply [workspace.sql](../db/workspace.sql) once as the AMP bootstrap admin after the control registry exists. New deployments apply it during registry bootstrap. Keep admin secrets off the web server. Do not reset or reseed historical schemas.
2. Apply [the membership and jobs migration](../db/auth_and_jobs.sql) after workspace.sql. Configure Clerk on the UI server with `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` and `CLERK_SECRET_KEY`. FastAPI needs the corresponding `CLERK_ISSUER`, `CLERK_AUTHORIZED_PARTIES` and server-only `CLERK_SECRET_KEY` for verified invitation acceptance. Local FastAPI can read the existing secret from ui/.env.local. Set the secret separately on Render. Use the same dashboard origin in QH_ALLOWED_ORIGIN and Clerk. QH_WORKSPACE_ROLES limits headless operator requests. Signed-in users receive permissions from AMP membership.
3. Supply distinct Meko identities through MEKO_RESEARCH_KEY, MEKO_SEGMENTATION_KEY, MEKO_COPY_KEY, MEKO_CHANNEL_KEY and MEKO_ANALYTICS_KEY. Allow the required ops artifact reads and deny raw access. Research needs brand knowledge search, copy needs promoted ops search. Keep ownership and promotion privileges on the backend only. Confirm each credential's actual account and datapack grants in Meko. Different token strings alone cannot establish separate accounts. For new lab runs, supply the additional bidder and analyst keys in [.env.example](../.env.example). The original restricted identity is retained for infrastructure checks and the arbiter.
4. Keep the same private HMAC secret across operator instances sharing a tenant. Rotate previously exposed credentials before using real data and plan a migration for existing tombstones if changing the HMAC secret.
5. Set QH_OPERATOR_TOKEN in ui/.env.local to match the backend. Use QH_ALLOWED_ORIGIN=http://localhost:3000 on both sides. Run `uv run uvicorn src.api.main:app --host 127.0.0.1 --port 8000` from the repository and `npm.cmd --prefix ui run start` after `npm.cmd --prefix ui run build`. Open http://localhost:3000/tool. The static homepage and historical report are available without a cloud connection.

## Opening the workspace

Sign in at /tool. A new owner starts in Contact policy. After saving a policy the next visit opens CRM import. A fresh snapshot opens Campaign plan. Measured campaigns reopen Lessons for review. The sidebar opens each assigned tool directly. No role selection or invitation is required. Team & invites lets the owner create one-time links. The recipient signs in with the matching verified primary email. A workspace selector separates personal and shared tools. A link to an unassigned tool opens an allowed view instead.

## Quiet AI

Use the Quiet AI button to ask about the active tool or choose a customer to see a role-filtered history. The assistant can propose actions and open the normal confirmation dialog. The [assistant and MCP guide](QUIET_AI.md) explains the seven external tools, session configuration and data boundaries.

## Run a campaign review

- Marketing operations sets the seven-day contact cap, enabled channels and blocked phrases. Copy an exact approved excerpt from the indexed brand playbook into the policy. For the sample brand, try “Never invent discounts or SLA numbers.” Exact spelling and capitalization matter.
- Import a CSV with the columns in [contacts.csv](../data/synthetic/contacts.csv). Use opaque IDs, never names, addresses or ticket text. Supply the exact lifecycle stage, preferred channel and number of prior contacts over seven days. One snapshot can contain up to 2,000 rows and 500 KB. Only accounts in the latest import are eligible. Earlier opt-outs, serious tickets and protected ownership survive a refresh. The snapshot expires after 24 hours. The CRM remains authoritative for activity.
- Support can open or resolve a critical hold. Sales can protect or release an account. Privacy can opt out or delete an account. These changes invalidate the plan. Deletion removes the AMP workspace profile, prevents reimport with the same reference and clears all linked lesson eligibility conservatively. Aggregate Meko artifacts, promoted memory, audit receipts, source CRM data, previous exports and backups have separate retention boundaries.
- Lifecycle builds a draft. Research verifies the brand passage and proposes an objective. Segmentation orders supplied lifecycle groups. Channel planning chooses review priority within the enabled channels. Each account retains its preferred channel. Copy drafts two screened messages for each stage without an approved lesson. The planner balances variants and avoids identical previous failures when possible. Approved lessons select one variant on later plans. Model inputs contain aggregate counts and templates. Customer references and contact details stay out of model inputs.
- Check the audience, decision trail, templates and channel assignments. Approve and export the reviewed CSV. The server rechecks current revision, eligibility, freshness and approval. The file contains CRM references and template tokens. Recheck current consent, limits and holds in the source CRM before any downstream action. Exports cannot be recalled.
- For a plan actually used, import a CSV with columns `account,converted` and exactly one yes or no outcome for each approved account. Use one observation window for both variants. The service never invents missing conversions. Results are aggregated and published to Meko. A lesson can be proposed when both variants have at least 30 observations and their 95% Wilson intervals do not overlap. This screening threshold does not ensure statistical power or causal identification. Inspect actual copy and counts before approval. Approving promotes the aggregate preference in Meko. Withdrawing it removes eligibility for reuse. Review candidates before refreshing the next snapshot.

## Example messages

These are illustrative renderings of the reviewed template library, separate from the historical model output.

| Segment | Example message |
| --- | --- |
| Activation | Welcome, Maya. Finish setting up your workspace. |
| Reengagement | Arjun, see what changed since your last visit. |
| Expansion | Sara, explore more ways to work with your team. |
| Post-resolution | Jules, how did your support visit go? |

## Verification

The earlier seed 101 figures are preserved at /evidence. Use a new experiment ID such as exp-frozen-v2 for the paired lab. Its revised simulator parameters are assumptions and cannot be compared directly with the previous run. See [the audit](BUILD_AUDIT.md) for recovery and remaining integration checks.

Run the following from the repository root on a dedicated test deployment. Setup uses bootstrap privileges for the additive migration. Use runtime credentials for application traffic. The last two commands create fresh AMP namespaces and write synthetic artifacts to the configured Meko resources. They consume model quota and can take several minutes.

```powershell
uv run python -m scripts.setup_workspace --confirm-live
uv run python -m scripts.check_agent_access --confirm-live
uv run python -m scripts.check_roles --confirm-live
uv run python -m scripts.check_plan_race --confirm-live
```

Save the namespace printed by the role suite. If interrupted after deletion and before the second draft, inspect the audit and reconcile ambiguous remote writes first. Then append `--resume <namespace>` to the role command. The script checks the committed action sequence before continuing.

For signed-in browser coverage, run local FastAPI and the production UI as described above. Use a Clerk development instance, Chrome and a dedicated AMP test environment. From the repository root run the following commands.

```powershell
Set-Location ui
node --env-file=.env.local scripts/check-onboarding.mjs --confirm-live
```

This creates temporary Clerk development identities, exercises onboarding and an invitation, then removes the identities. Synthetic membership and audit rows persist in AMP. The older operator-only browser regression uses an isolated 87-account workspace and a UI built without Clerk. It does not exercise signed-in onboarding.
