# Quiet Hours implementation and live integration audit

## Twenty-seed workspace trial and live command audit

[Hosted workspace](https://quiet-hours-self.vercel.app/tool) · [Owner monitoring](https://quiet-hours-self.vercel.app/status) · [Release changes](https://github.com/chauhanaman41/ContextCon/compare/9c54cd3...e0ffae6) · [Verified trial summary](evidence/full/summary.json)

### What the evidence shows

**1,370/5,257 (26.06%) with the second plan versus 1,171/5,257 (22.28%) repeating the original messages.** The pooled difference was +3.79 percentage points. The equal-weight seed mean was +3.80 points with a 95% paired seed bootstrap interval of +1.24 to +5.77 points. Of 20 seeds, 17 improved, 0 tied and 3 declined against simple repetition.

**The stronger comparison matters.** Rotating the message for previous non-converters yielded 1,561/5,257 (29.69%). Against rotation the second plan averaged -3.62 points with a 95% paired seed bootstrap interval of -6.19 to -1.75 points. Reported outcomes are synthetic. The experiment does not support a blanket claim that this policy increases conversion.

The hosted trial used 7,200 synthetic profiles over 40 cycles. 18 of 20 seeds approved an activation lesson. Of 4,316 changed decisions, 1,419 were deferrals and 2,897 changed the message. Cycle one had 1,491 activation conversions. Holdout conversions were 50 and 59 across 660 holdout assignments per cycle.

| Seed | Activation N | C1 | C2 | Repeat | Rotate | Changed | Deferred | Lesson |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| [101](evidence/full/paired-101.json) | 261 | 86 | 74 | 58 | 79 | 201 | 70 | yes |
| [102](evidence/full/paired-102.json) | 261 | 62 | 87 | 70 | 84 | 216 | 85 | yes |
| [103](evidence/full/paired-103.json) | 260 | 73 | 80 | 70 | 85 | 209 | 79 | yes |
| [104](evidence/full/paired-104.json) | 265 | 77 | 69 | 52 | 75 | 214 | 81 | yes |
| [105](evidence/full/paired-105.json) | 265 | 60 | 81 | 63 | 89 | 221 | 88 | yes |
| [106](evidence/full/paired-106.json) | 266 | 83 | 81 | 73 | 89 | 209 | 76 | yes |
| [107](evidence/full/paired-107.json) | 260 | 76 | 71 | 53 | 70 | 208 | 78 | yes |
| [108](evidence/full/paired-108.json) | 263 | 75 | 74 | 60 | 81 | 210 | 78 | yes |
| [109](evidence/full/paired-109.json) | 265 | 69 | 28 | 61 | 86 | 265 | 0 | no |
| [110](evidence/full/paired-110.json) | 260 | 68 | 73 | 56 | 82 | 209 | 79 | yes |
| [111](evidence/full/paired-111.json) | 263 | 82 | 67 | 62 | 76 | 207 | 75 | yes |
| [112](evidence/full/paired-112.json) | 267 | 78 | 65 | 56 | 71 | 214 | 80 | yes |
| [113](evidence/full/paired-113.json) | 262 | 72 | 26 | 48 | 63 | 262 | 0 | no |
| [114](evidence/full/paired-114.json) | 264 | 74 | 80 | 59 | 86 | 214 | 82 | yes |
| [115](evidence/full/paired-115.json) | 262 | 79 | 63 | 38 | 62 | 203 | 72 | yes |
| [116](evidence/full/paired-116.json) | 263 | 75 | 78 | 63 | 77 | 215 | 83 | yes |
| [117](evidence/full/paired-117.json) | 262 | 72 | 63 | 50 | 76 | 210 | 79 | yes |
| [118](evidence/full/paired-118.json) | 261 | 68 | 67 | 51 | 78 | 215 | 84 | yes |
| [119](evidence/full/paired-119.json) | 263 | 84 | 73 | 56 | 75 | 203 | 71 | yes |
| [120](evidence/full/paired-120.json) | 264 | 78 | 70 | 72 | 77 | 211 | 79 | yes |

Each row uses 360 synthetic accounts, 338 eligible, with 33 held out across both stages. The paired denominator is activation only. Holdout counts cannot be directly compared with that subset. A deferred account stays in the denominator and gets its untreated conversion draw. Changes count different copy and deferrals. A change may also come from regeneration when no lesson qualified. The previous three-record pilot below is excluded from this evaluation.

The hidden [response model](../ui/scripts/paired-model.mjs) gives matching length a large 38-point bonus, with an 82% tendency toward shorter messages in activation. It uses actual message length and the midpoint of the original pair, even for regenerated copy. Seed 109 approved no activation lesson and generated two longer messages. Its cycle-two outcome was 28 versus 61. The scoring model penalized both new messages for customers who preferred shorter copy. Seed 120 also lost despite applying a lesson. These outcomes remain in the results.

The primary comparator freezes the first plan, avoiding a second stochastic model call. The exploratory rotation comparison was added after inspecting some results. It reuses the original pair, keeps the original copy for cycle-one converters and tries the other message for everyone else. It ignores what the lesson recommended. It is a diagnostic control, not a randomized field test. Neither comparison establishes the causal value of Meko. The seed bootstrap uses the project's Python Random(101) and linear percentile interpolation. It resamples whole paired seeds rather than individual accounts.

All 20 records passed deterministic replay. The Meko analytics reader retrieved both operations artifacts and verified the canonical SHA-256 values. The record bundle was `1c7552bd184e7963ee6ed9edd0c7dee8253747cfe45ec120e02eb74f5be91a05` and the summary was `97d27a60a0806eb962bbfdec985dd01d6c1bade5b3f359690501b28386efff8c`.

The runs span builds 9c54cd3, 8d90fc4 and e0ffae6. The scoring function and targeting rule were held fixed. Incomplete workspaces were retried after indexing failures, transient network errors and an interrupted test session. Only the first complete result per seed was kept. Provider output and workspace IDs vary on fresh runs. These intervals describe seed variation conditional on completed trials. They do not measure model variability or infrastructure reliability.

The second plan made 1,419 fewer activation contacts than either comparator. Rotation produced 191 more conversions, at the cost of those additional contacts. This test does not price contact fatigue beyond its fixed simulated assumptions. No targeting rule was changed after observing the results.

### Live roles and safety checks

The browser used one temporary owner and five independently invited, single-role Clerk test identities in a fresh workspace. Each user submitted natural language, checked the review card, confirmed it and verified the persisted revision and effect. No revision changed at the review step. The suite checked the CSV download, typed deletion confirmation, account selection changes, privacy chat history and role boundaries. It forced two qualifying lesson candidates solely for branch coverage. These 162 test references are excluded from the benchmark.

| Department | Commands confirmed | Unauthorized writes denied |
| --- | --- | ---: |
| Operations | Save policy, import snapshot | 13 |
| Support | Place hold, resolve hold | 13 |
| Sales | Protect, release | 13 |
| Privacy | Opt out, delete | 13 |
| Lifecycle | Plan, approve, export, record results, reject a lesson, approve a lesson, withdraw a lesson | 8 |

**15/15 confirmed actions, 60/60 forbidden writes rejected and 5/5 non-owner monitor requests rejected** on both [8d90fc4](evidence/full/commands-8d90fc4.json) and [e0ffae6](evidence/full/commands-e0ffae6.json). The final [owner view](evidence/full/monitor-e0ffae6.json) reported 3 completed jobs, no failures or stalls, 5 model operations, 1,114 reported tokens, no missing usage and an estimated USD 0.000572 at list prices. Its job completion p95 was 42.6 seconds from only three jobs. Command elapsed times include browser interaction and verification reads. [Earlier monitor snapshot](evidence/full/monitor-8d90fc4.json).

The final hosted checks confirmed a successful Vercel deployment and an authenticated Render monitoring endpoint. The production build and TypeScript checks passed along with 158 local tests. Earlier attempts included an invitation connection reset, a cold-start timeout and a missing proposal. Completed test runs removed the temporary Clerk identities. Cleanup of identities from the interrupted session could not be verified.

### Fixes and remaining boundaries

- Action requests now publish the server-selected proposal to Meko and check the restricted reader's artifact hash before presenting it. This eliminates a redundant model call. The mutation still requires a human. Chat feedback can match equivalent topic sets for permitted reads. Conflicting ratings abstain. It cannot override permissions or train a model on customer records.
- The Meko lookup alternates the digest and exact promoted text after a miss, widening to 50 candidates. Every hit still requires the pinned digest. A restricted live search missed the approved seed 108 artifact in its top five and found it when widened. Rule errors inside grouped transport failures retain safe user-facing messages.
- Startup allows two minutes with bounded retries for membership and status reads only. Authorization failures stop immediately. Owner-only metrics cover workspace jobs, receipt-backed token usage, published list price estimates and the application plan quota. [Google standard pricing](https://aistudio.google.com/docs/pricing) is a reference for estimating Gemini 3.5 Flash-Lite usage. Billing, provider outages and uptime monitoring outside the running app remain separate.
- Chat history expires after 30 days or 40 turns. The AMP sweep runs at startup and hourly while the service is awake. It clears expired chat responses, masks older expired invite addresses and prunes rate events. Deletion purges linked account turns across recorded actors, including former members. The audit, tombstones, active CRM data and unresolved journal writes remain. Provider backups, existing artifacts and downstream files cannot be physically erased by this workflow. Live verification checked a recent sweep and immediate deletion. The 30-day boundary was tested with controlled timestamps.
- The commissioned 20-seed **workspace** trial is separate from the historical 500-account E1–E4 lab with governance sweeps. Direct AMP access from the runner closed before TLS negotiation. The lab advance stopped before it could query its scenario registry. Hosted AMP worked. No access restrictions were weakened and no E1–E4 completion is inferred.
- The connected Clerk project has development credentials only. [Clerk's Vercel deployment guide](https://clerk.com/docs/guides/development/deployment/vercel) requires a domain with DNS control for production. The shared Vercel address is unchanged. No real customer delivery or production identity certification is claimed.

### Reproduce

Run from ui with the configured development Clerk test keys and Chrome. These commands use live Meko, AMP and inference capacity. The full command preserves completed records under reports/full and resumes missing seeds. Use a clean output directory for a fresh independent trial.

```sh
node --env-file=.env.local scripts/paired-demo.mjs --confirm-live --hosted --full
node --env-file=.env.local scripts/check-onboarding.mjs --confirm-live --hosted --matrix --boundaries --design
```

From the repository root, verify the checked-in records with Node 22+. After reviewing a new sample, copy its 20 completed files to docs/evidence/full before publishing. The publisher checks all assignments, uploads the records to Meko, retrieves them using the analytics identity and calculates and verifies the summary.

```powershell
node ui/scripts/verify-paired.mjs (Get-ChildItem docs/evidence/full/paired-*.json).FullName
uv run python -m scripts.publish_paired --confirm-live --full
uv run python -m pytest tests/unit tests/test_meko_contract.py tests/test_scaffold.py -o addopts="" -q
npm --prefix ui run typecheck
npm --prefix ui run build
```

## Historical three-seed pilot and earlier command audit

[Live workspace](https://quiet-hours-self.vercel.app/tool) · [Command guide](QUIET_AI.md) · [Implementation changes](https://github.com/chauhanaman41/ContextCon/compare/c69b8cd...f71673e)

**What changed for a user**

Ask "List urgent tickets", choose an account, ask "Place a support hold" and check the account on the review card. Nothing changes until the second confirmation. A lifecycle user can inspect the resulting exclusion without seeing the raw ticket. Operations can attach a CRM CSV in chat. Lifecycle can inspect drafts, approve, export and import results. Approved lessons affect both targeting and copy. Feedback changes which allowed read source Quiet AI consults for a repeated question. It never turns a chat response into evidence.

### Two-cycle trial with hidden customer preferences

**221/788 (28.05%) versus 183/788 (23.22%)** under the same cycle-two draws. The difference is **+4.82 percentage points** against a frozen repeat strategy. These are simulated outcomes from an intentionally strong preference model. The earlier seed 101 memory ON/OFF lab result of 28/450 versus 29/450 and the 14% holdout remain separate negative evidence. This study cannot overturn that result or establish a real conversion benefit.

| Seed and evidence | Activation N | Cycle 1 conversions | Cycle 2 conversions | Frozen repeat | Decisions changed | Deferred | Holdout conversions C1 / C2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [101](evidence/paired-101.json) | 261 | 89 | 78 | 61 | 191 | 60 | 4 / 6 |
| [202](evidence/paired-202.json) | 264 | 74 | 69 | 60 | 214 | 82 | 3 / 3 |
| [303](evidence/paired-303.json) | 263 | 69 | 74 | 62 | 212 | 80 | 4 / 3 |
| Total | 788 | 232 | 221 | 183 | 617 | 222 | 11 / 12 |

- Each seed starts with 360 synthetic accounts. Of 338 eligible, 33 are withheld from both plans using a keyed split. Holdout totals include both stages, so they are not a matched activation comparison. The paired analysis uses the same activation accounts in each arm, including deferrals. Of 617 changes, 395 switched messages and 222 skipped an identical recent failure. Conversion counts were lower in cycle 2 than cycle 1 overall.
- The [hidden response model](../ui/scripts/paired-model.mjs) assigns a latent preference for shorter copy to 82% of activation accounts in expectation and 42% of the other stage. It compares actual text lengths within the original pair. Matching adds 38 percentage points. The simulator also includes baseline propensity, recent contacts, fatigue and an independent conversion draw for each cycle. A withheld account has only baseline propensity. The CRM and agents never receive latent preferences, draws or the holdout list.
- The benchmark script approves qualifying cycle-one evidence in an isolated synthetic workspace. In the product a person reviews the recommendation. The next plan verifies promoted evidence, prioritizes the strongest qualifying stage and respects the approved copy, consent and preferred channel. Deferral uses a seven-day window since the observed result. Each JSON contains the targeting explanation, trace digests, templates and activation assignments in account order. Digits are zero-based variant indices, x denotes a deferral and a dash denotes exclusion or holdout.
- The comparison repeats the exact first plan under cycle-two draws. It avoids a second model call for the comparator. It measures the **combined** change in copy and targeting against simple repetition. It does not isolate the value of Meko, compare against a fully replanned memory-off agent, or measure real-world causal lift. Live generations and workspace-specific assignments can vary. Replay of the saved assignments is deterministic.
- Meko operations artifact SHA-256 `d611b5ee979f719b1895ad93793e122aca7a5e2757bf359fc747424bf08afb91` retrieved and verified by the analytics reader. Hosted AMP processed the actual campaigns. Direct local AMP access failed during the archive step. The standalone report publisher uses the verified manifest session and content-addressed artifact upload. No customer state is written by the publisher.

### Checklist boundaries

| Items | Implemented path and limits |
| --- | --- |
| 1–10 | CRM schema checks, opaque references, case protections, scoped history and 24-hour freshness. Stage and rolling contacts are supplied by the CRM. Pattern checks cannot prove that arbitrary IDs are anonymous. Policy digests and exact brand passage search support review. |
| 11–30 | Workspace research, segmentation, channel, copy and analytics use scoped Meko readers and checked artifacts. The competing promo, onboarding, win-back and nurture bidders, deterministic arbitration, service exceptions and reason codes belong to the synthetic lab. Workspace copy is message text. |
| 31–40 | Guard checks before approval and export, invalidation, approved passage and copy screening. This is a planning and export tool. Final dispatch guards and concurrent budget accounting apply to the synthetic sink. A downstream CRM must still check live consent and contact limits. |
| 41–50 | Separate datapacks, hash-verified artifact retrieval, restricted searches, promoted knowledge, AMP write journal and usage receipts. The searchable memory contains safe totals and a digest. The scoped artifact carries preference and outcome history without stable CRM keys. Production grant changes and unresolved remote writes require operator review. |
| 51–60 | This trial used three seeds. Existing lab code includes E1–E4, bootstrap and sensitivity analysis. A new 20-seed suite was not run. Approved lessons can be withdrawn. |
| 61–70 | Scoped audit, deletion, tombstones, conservative invalidation, Clerk membership, roles and invitations. Chat stores at most 40 turns per scope. No blanket physical erasure or automatic retention across exported files and remote artifacts is claimed. Hosted QA uses test Clerk identities. |
| 71–78 | Job IDs bind actor, workspace and key. A changed payload conflicts. An active polling client resubmits after two minutes, with AMP session locking to prevent concurrent execution. Recovery requires the original command. A worker crash was not forced. No database migration was needed. |
| 79–85 | All 15 workspace commands have chat proposals, role checks and confirmation. Chat keeps account context, streams guidance, labels sources and supports read feedback. External MCP has a deliberately smaller permission set. Arbitrary administrative commands and unrestricted department knowledge are unavailable. |
| 86–93 | Onboarding, role screens, campaign trace, practice and evidence remain separate surfaces. Tool commands route through the normal authenticated workspace handlers. |
| 94–100 | See the checks below. Timings, quotas and usage receipts are operational signals. They do not provide continuous billing reconciliation or independent uptime monitoring. |

### Verification and reproduction

- 151 local unit, scaffold and Meko contract checks passed. TypeScript and the production Next.js build passed. All three archived records replayed exactly.
- Hosted Playwright on b695baa exercised all five owner department views, policy and import, confirmed support hold and resolution, feedback reuse, account history, cancellation before and during inference, invitation and member restrictions, MCP OAuth refresh, assistant grounding, job polling and draft review. Two sample replies showed facts after 391 and 360 ms and completed after 4.17 and 4.15 seconds. These are individual samples. Only support writes were exercised through chat. All commands were checked for routing and role access locally.
- Seed 303 tested identical job retries and changed-payload conflicts for plans, results and acceptance. Earlier attempts failed during planning or workspace startup. One MCP plan also failed before the search change. Nested error handling now exposes a safe category. Index polling can search both the digest and promoted text with the same digest requirement. No incomplete run contributed conversions. Test users were removed.
- On f71673e the deployed support flow passed again, including a follow-up that narrowed urgency to P1 and returned only AC103 from eight accounts.

From the repository root, verify saved results with Node 22+ or run the local checks.

```sh
node ui/scripts/verify-paired.mjs docs/evidence/paired-101.json docs/evidence/paired-202.json docs/evidence/paired-303.json
uv run python -m pytest tests/unit tests/test_meko_contract.py tests/test_scaffold.py -o addopts="" -q
npm --prefix ui run typecheck
npm --prefix ui run build
```

Run these from ui with the project's test Clerk configuration and Chrome. They consume live Meko and model quota and create synthetic workspaces. Use `--seed=303` to run a single seed. Results go to reports. Review the files before replacing archived evidence.

```sh
node --env-file=.env.local scripts/paired-demo.mjs --confirm-live --hosted --check-retry
node --env-file=.env.local scripts/check-onboarding.mjs --confirm-live --hosted --tasks --quiet --cancel --design --mcp
```

## Quiet AI cancellation and latency · a013487

[Hosted workspace](https://quiet-hours-self.vercel.app/tool) · [Release diff](https://github.com/chauhanaman41/ContextCon/compare/b907087...a013487)

### What Stop does

- The production browser connects directly to Render for the streaming POST with the signed-in user's short-lived Clerk session. Development and operator access retain the server proxy. No operator or Meko key is sent to the browser.
- Stop aborts the browser stream immediately. An authenticated confirmation request targets the same user, workspace selection, role and idempotency key. Render retains the outcome for 30 seconds to handle disconnects that arrive before confirmation.
- During setup the turn cannot enter inference after cancellation. During inference the worker cancels the task including its HTTP stream, retries and repair. Confirmation waits for task cleanup. AMP records an interrupted inference as terminal with usage unknown. A verified answer that finished before Stop may still save. Closing the panel alone keeps a turn running.
- Token billing is outside the app's control. Cancellation cannot retract tokens already processed or confirm the provider's final bill. The active-turn registry is process-local. Multiple replicas would require shared cancellation routing for the explicit confirmation path.

### Performance and validation

One AMP connection now serves each turn with independent journal commits. The owner checks the pinned manifest in the turn's Meko conversation while the restricted agent establishes its session. No cross-user cache is used. The final role and revision checks still run.

Chrome timings in milliseconds from submission. Facts are authorized workspace data. First text measures the first model fragment. Completion includes verification and saving.

| Build and question | Facts | First text | Chunks | Completion |
| --- | ---: | ---: | ---: | ---: |
| cfe068d · explain | 546 | 4,372 | 3 | 5,744 |
| cfe068d · history | 1,293 | 5,160 | 2 | 6,378 |
| 1ed9a16 · explain | 379 | 6,627 | 3 | 7,738 |
| 1ed9a16 · history | 1,047 | 6,336 | 2 | 7,431 |
| a013487 · explain A | 409 | 3,908 | 2 | 4,683 |
| a013487 · history A | 376 | 5,560 | 2 | 7,828 |
| a013487 · explain B | 383 | 3,085 | 2 | 3,726 |
| a013487 · history B | 476 | 6,035 | 2 | 6,757 |

Both successful account explanations completed 18–35% faster than the earlier sample. Both history follow-ups were slower than the earlier sample. Authorized facts arrived in under half a second in all four completed final-build requests. These are individual network observations under varying load, with an additional failed repeat described below. They cannot establish a general speedup or reliability rate.

### Live integration checks

- The Next.js production build passed. All 136 Python unit and contract tests passed with one Starlette TestClient deprecation warning. Vercel returned success and Render reported a013487 live.
- Eight public routes passed at 1280 and 390 pixels, including the shell, practice workflows, evidence, intentional 404 and authentication return routes. All five signed-in areas passed navigation and width checks. Saving a policy, importing eight synthetic accounts, reloading, chat history, expanded mode and mobile table width passed.
- The live browser clicked Stop during shared context retrieval and again at the writing phase. Render returned prevented and interrupted respectively on both 1ed9a16 and a013487. Each time the test verified no article and no persisted turn before sending a new question. The earlier proxy-only implementation was too slow to interrupt a short reply, which led to the direct connection and immediate abort.
- An earlier campaign run rejected an invalid model choice. Research, segmentation and channel decisions now send an allowed-value schema on initial and repair requests while retaining server validation. A status-read timeout also exposed a test harness issue. The harness retries transient polling failures within its existing deadline without replaying mutations.
- The 15-revision synthetic test passed both campaign cycles. It exercised policy and imports, support hold and resolution, sales protection and release, opt-out and deletion, planning, approval, export, outcome import, lesson approval and subsequent reuse. Each plan covered 83 accounts. The second selected the approved variant for all 81 activation accounts and included lesson evidence. Synthetic outcomes do not measure conversion lift.

### Exceptions and recovery

During an additional concurrent timing run one synthetic explanation failed before an answer was confirmed. The AMP inference checkpoint with run prefix `quiet-de0fe6` at 09:39:56 UTC on 2027-01-01 had no receipt. Redacted Render HTTP status entries did not establish a unique provider outcome or billable usage. This was a separate turn from both interrupted calls. Leave it pending until the provider confirms absence or supplies a verified usage receipt for reconciliation via `scripts/reconcile.py`. Do not infer zero usage or replay the same operation. New turns in the standalone rerun succeeded.

The browser's OAuth consent navigation hit a 30-second timeout once. The test harness now permits 90 seconds for that navigation. The full standalone rerun passed invitations, switching workspaces, member scope denial, owner and member OAuth refresh, all seven public MCP tools, Quiet AI grounding, campaign polling and trace review. Temporary users were removed. The hosted site still uses Clerk development authentication and synthetic delivery only. Both final-build interruptions had terminal AMP receipts and no pending writes for those turns.

Run from `ui` with the existing test configuration. These commands use live service quota.

```sh
node scripts/check-redesign.mjs --hosted
node --env-file=.env.local scripts/check-onboarding.mjs --confirm-live --hosted --quiet --design --cancel --mcp
node --env-file=.env.local scripts/check-onboarding.mjs --confirm-live --hosted --cycles
```

## Earlier streaming workspace · cfe068d

[Quiet Hours](https://quiet-hours-self.vercel.app/tool) now displays the contact policy redesign and dock. Render reported the application commit live. The Vercel production domain served the new stylesheet and streamed the browser requests through to FastAPI.

### Browser timings

Measurements in milliseconds from submission in Chrome. These are individual synthetic tests on the hosted app, with live Clerk development authentication, AMP, Meko and model inference. The browser measured receipt of each event, excluding the locally rendered snapshot and phase labels.

| Request | Authorized facts | First model text | Text chunks | Verified final response |
| --- | ---: | ---: | ---: | ---: |
| Explain AC103 | 546 | 4,372 | 3 | 5,744 |
| Follow-up about history | 1,293 | 5,160 | 2 | 6,378 |

A separate same-machine replay of the AC103 question against local Next.js and FastAPI with live remote services received facts at 6.904 s, first model text at 29.976 s and completion at 46.284 s. The earlier local development request took 80.220 s. The observed reduction in completion time was about 42%. These are single samples with different build modes and network conditions. They do not establish a percentile or isolate the contribution of each optimization.

Quiet AI now requests streamed model output with usage receipts. The browser receives sanitized guidance fragments from the provider through an NDJSON response. The server reuses the Meko owner session and AMP journal connection within one turn. Individual write checkpoints still commit independently. The restricted reader uses its own credentials. Clear read-only requests can display authorized facts early. Actions stay unavailable until the final revision and permission check. The MCP tools retain their JSON response format. Stopping the display does not cancel remote writes already in progress.

### Release checks

- The production Next.js build passed. 132 Python tests passed, including incremental delivery and interrupted stream handling. One Starlette TestClient deprecation warning remains.
- All eight public pages passed at 1280 and 390 pixels. The browser checked sign-in and invite redirects, intentional 404, example rotation, tour, search, settings, theme, language, help, notifications, practice workflows and evidence views.
- All five signed-in areas passed desktop and mobile tab navigation. Policy save, eight-account import, reload, account explanation, follow-up history, mobile chat width, expanded view, invitation, restricted access and workspace switching passed.
- Both owner and restricted member completed OAuth and token refresh. The member was denied the privacy audience. The owner exercised all seven MCP tools, including reading a scoped account, asking Quiet AI, starting a campaign, polling and checking the resulting trace.
- The separate 15-revision campaign test passed both cycles with 83 planned accounts per cycle and the expected variant for all 81 activation accounts. Synthetic outcomes test lesson reuse only. No real customer was contacted.
- A network timeout interrupted the first sign-in attempt. The leftover synthetic identity was identified by its exact creation timestamp and test pattern and removed. The successful runs removed their temporary users. One Clerk token request logged a closed browser during teardown after successful assertions and cleanup. The development Clerk and synthetic-only restrictions described below still apply.

From ui run `node scripts/check-redesign.mjs --hosted`, `node --env-file=.env.local scripts/check-onboarding.mjs --confirm-live --hosted --quiet --design --mcp` and `node --env-file=.env.local scripts/check-onboarding.mjs --confirm-live --hosted --cycles`. These checks consume live service quota.

## Earlier local workspace and Quiet AI redesign

The supplied contact policy prototype informed the bottom dock, three-step navigation, typography and live summary. The existing role permissions, review dialogs and synthetic-only workflow remain in place. The [Quiet AI guide](QUIET_AI.md) explains the new response format and storage limits.

- The Python suite passed 130 tests. One Starlette TestClient deprecation warning remains.
- The local production build passed the public browser suite at 1280 and 390 pixels across eight routes, including the home tour, settings, practice and evidence interactions.
- The local production-mode UI and API used live development Clerk, Meko, AMP and inference with synthetic data. All five work areas passed desktop and mobile navigation. Policy save, import, reload, invite acceptance, membership boundaries and workspace switching passed. Both temporary users were removed.
- Quiet AI explained the AC103 support hold, retained the selected account through a history follow-up and displayed its activity and source in the expanded view. The mobile dialog width check passed. The first measured development reply took about 80 seconds. The snapshot and elapsed time help during the wait. This is not streaming generation. The revised guide, privacy wording and account-clearing list shortcut were finalized after the two-turn test.
- Reproduce from ui with the local API and frontend running using `node --env-file=.env.local scripts/check-onboarding.mjs --confirm-live --quiet --design`. This consumes live service quota. The release below predates these local changes.

## OAuth release

The hosted app uses Clerk development credentials. The owner chose to keep the shared Vercel address without a custom domain. [Clerk's Vercel deployment guide](https://clerk.com/docs/guides/development/deployment/vercel) requires DNS control of an owned domain for production keys. No production instance was created. Use synthetic data only.

- **d0957ac** registered the Render MCP URL with the development instance and deployed the protected resource metadata and OAuth token checks. The API verifies signed access tokens against Clerk's issuer and the exact MCP audience. Browser sessions use the separate REST authentication path. The private ASGI request scope passes a verified principal into the same workspace access checks.
- **Signed-out redirects** returned 307 for both /tool and /invite/synthetic-check, retaining the requested destination. The live desktop and mobile browser suite passed all eight public routes, sign-in and invite redirects, interactive controls and the intentional 404 for unknown URLs.
- **Campaigns** reached revision 15 on d0957ac, with all five work areas exercised. The two 83-account drafts and 81 activation decisions matched expectations for the controlled synthetic results. This verifies learning reuse, without establishing conversion lift.
- **25c831e** added a public desktop client with a loopback callback, state validation, S256 PKCE, in-memory refresh and one retry on HTTP 401. [Connection and test guide](QUIET_AI.md). The test advances the client clock after initialization, then obtains a new access token from the real Clerk token endpoint before listing tools. This does not measure a full token lifetime. A cold endpoint initially timed out during Clerk discovery. A subsequent check passed the required metadata checks and recommended scope guidance, which was added.
- **Local verification** passed 124 Python tests including OAuth versus session token separation and denial of wrong or additional audiences. One Starlette TestClient deprecation warning remains.

### OAuth integration results

The browser suite passed again after the desktop client release. Both temporary Clerk identities completed separate grants and automatic token refresh. The restricted member was denied access to the privacy audience. Owner checks covered the seven hosted tools, including AC103 support-only fields, a grounded Quiet AI response, an asynchronous draft, polling and a nonempty decision trace. All five workspace views, policy, import, reload, Quiet AI expansion, invite acceptance, deep-link restriction and switching passed. The test runner removed both temporary identities. Synthetic state remains in Meko and AMP.

Clerk's follow-up discovery check advised removing offline_access from resource guidance. The final adjustment advertises openid and leaves offline_access to the client. The bridge requests it to refresh during a running session. Clients reconnect on restart. Development authentication and possible hosting cold starts remain operational limitations.

Render confirmed 520bc66 live. The final Clerk check passed all eight applicable static checks, including scopes, discovery and audience. Dynamic registration was inapplicable. Clerk did not perform runtime checks. The independent live test repeated authorization, initialization, automatic refresh and tool listing successfully on this release and deleted its test user.

## Historical hosted workspace release

[Quiet Hours](https://quiet-hours-self.vercel.app) runs on Vercel. The [Streamable HTTP MCP endpoint](https://quiet-hours-api.onrender.com/mcp) runs on Render. Use the [client setup guide](QUIET_AI.md) for authentication. A browser visit without credentials should return 401.

The illustrated design uses a clickable owl to demonstrate contact decisions, simplified navigation, shared cards and typography, and motion preferences. The same design covers the account pages, invite flow, practice, campaign workspace, Quiet AI, documentation, evidence, service status, privacy, app map and experiment lab. Existing role restrictions and confirmation prompts remain in force.

### Live evidence by build

- **d703065** ran the hosted browser and two-cycle checks against Clerk development identities, AMP, Meko Cloud and inference. The owner opened all five work areas and their tabs at 1280 and 390 pixels. Policy and eight-account import survived reload. Quiet AI explained AC103's support hold and expanded to full screen. A restricted invitee joined, stayed in the permitted view on a privacy deep link, received a denial on a privacy tool and switched workspaces.
- **Campaign test on d703065** exercised all 15 revisions, including holds and resolution, protection and release, opt-out, deletion, planning, approval, synthetic export, results, lesson approval and reimport. Of 88 synthetic accounts, each plan included 83. Cycle two recorded a lesson reference and used the approved variant for 81 of 81 activation accounts. Outcomes were assigned by variant to test learning. This provides no estimate of real conversion lift.
- **eae9b33** fixed cramped desktop navigation, added intermediate width checks and separated MCP tool workers from the API thread pool. Public pages and interactions passed. The menu opened without overflow at 320, 390, 768 and 1024 pixels. Extended MCP testing failed on an unlabeled assertion after the support projection check. A separate signed-out check revealed an external hosted sign-in screen.
- **b6455bb** configured the first-party sign-in and sign-up pages, preserved invite destinations and constrained five preset questions to their specific read-only intents. Added individual failure messages for the MCP checks. Local results were 123 passing Python tests and a successful Next.js production build. The Starlette TestClient deprecation warning remains.

### Final hosted checks on b6455bb

| Check | Observed result |
| --- | --- |
| Render and Vercel | Render reported the application commit live. Vercel served the new design and Clerk redirect behavior. |
| [Browser regression](../ui/scripts/check-redesign.mjs) | All eight public routes passed at 1280 and 390 pixels. Desktop spacing passed at 1051, 1150, 1280 and 1366 pixels. The owl, carousel, tour, 404, search, language, theme, help, notifications, practice editing, undo and restore, import preview and evidence table passed. |
| Sign-in | Chrome loaded the in-app sign-in form and preserved the requested tool or invitation path. A separate non-browser deployment poll expected a redirect on /tool and instead got HTTP 404. Use a browser for the protected document flow. |
| [Clerk workspace](../ui/scripts/check-onboarding.mjs) | All five work areas and their tabs passed at both widths. Import, persistence, AC103 explanation, full-page Quiet AI, invitation acceptance, role denial and workspace switching passed. The final run removed two temporary Clerk identities. |
| Remote authentication | Missing and invalid bearer tokens each returned 401 with a Bearer challenge. A disallowed origin returned 403. The invited lifecycle member could not query the privacy audience. |
| Remote tools | Initialization, discovery of seven tools, workspace status, support-only profile, lifecycle audience and Quiet AI grounding passed. The public client submitted a draft, polled it to completion and verified a nonempty decision trace and a one-step revision increase via campaign review. The two-cycle test above used the workspace API. |

To reproduce from ui, run `node scripts/check-redesign.mjs --hosted`, then `node --env-file=.env.local scripts/check-onboarding.mjs --confirm-live --hosted --quiet --mcp` and `node --env-file=.env.local scripts/check-onboarding.mjs --confirm-live --hosted --cycles`. These runs use live services and consume quota.

### Scope

Tests use synthetic data only. Temporary Clerk users are deleted by the test runner. Synthetic records and traces remain in AMP and Meko. This earlier build used session JWTs. The OAuth release above supersedes that flow. Approval, export, deletion, policy changes and member administration remain outside the seven MCP tools. Production Clerk credentials, real customer delivery, exhaustive load testing and independent security certification are outside this verification.

## Quiet AI and application MCP verification

The [new workspace assistant and MCP server](QUIET_AI.md) ran locally against live Meko Cloud, AMP, model inference and Clerk development accounts. This section records the pre-release checks.

| Objective | Evidence and boundary |
| --- | --- |
| Unify context | A role-scoped read combines profile, activity changes, contact policy, results and applicable lessons. The brand source is verified against the separate brand datapack. AMP keeps pseudonymous history in the workspace. This is a logical join, not a single unrestricted physical datapack. No backfill of unavailable CRM interactions was attempted. |
| Coordinate agents | The shared brief included 83 returning eligible customers and the approved activation preference. Research, segmentation and channel selection fed copy generation. Analytics evaluated results. Stage labels come from imports and preferred channels remain authoritative. Personalization uses stage, audience context and prior variant history, with a first-name merge field. |
| Learn from results | Both campaigns planned 83 accounts from 88 synthetic imports. Five references were excluded or deleted. The approved activation artifact supplied the exact winning wording to 81 of 81 activation accounts in Cycle 2. The next brief explicitly preferred variant 0 and discouraged variant 1. Deliberately separated outcomes prove retrieval, not effectiveness. Other dimensions such as send time do not have independent promotion policies. |
| Govern access | All 5 permitted reads and 80 expected denials passed. All 15 primary mutations passed immediate replay and stale retry checks. MCP projected only permitted timeline fields in five views. Quiet AI checked membership and revision again after inference. Write suggestions require UI confirmation. |

### Verification details

- **Campaigns.** Final [role test](../scripts/check_roles.py) workspace `58bf9cb9303a47628b4783f641ae4cf7` reached revision 15. The second draft remains unapproved. A separate AMP read compared exact wording and verified zero pending CRM and Quiet AI journal entries at that checkpoint. The initial timeline import had a duplicate argument error, corrected before the successful rerun.
- **Assistant.** Chrome exercised policy creation, eight-account import, reload, five tools, desktop and mobile navigation, expansion of Quiet AI, explanation of the AC103 support hold, invite acceptance, restricted access and workspace switching. Temporary Clerk users were removed. One token-refresh request reported a closed browser during teardown after all assertions passed.
- **MCP.** The official Python SDK client discovered and called all seven stdio tools. The test covered a stale plan job, polling, account history, campaign review, pagination, replay and reading back a saved assistant turn. A concurrent revision change produced 409 during the first run. The stable-revision retry passed. External clients require an authorized session. The MCP host does not receive owner credentials.
- **Build.** 117 local pytest cases passed. One Starlette TestClient deprecation warning remains. Python compilation and the Next.js production build passed. Test commands and security boundaries are in the assistant guide.

- **Async result access.** [The live job regression](../scripts/check_quiet_job.py) started a fresh one-account campaign in an isolated workspace. The support identity received 403, the authorized lifecycle read returned the completed draft, and after privacy deleted the synthetic account a repeat job read returned 409. New completed jobs store only a revision pointer.

### Public data comparison

[Moro, Rita and Cortez, UCI Bank Marketing (2014)](https://doi.org/10.24432/C5K306), CC BY 4.0. The [reproduction script](../scripts/benchmark_memory.py) uses bank-full.csv in source order. It replaces identity with synthetic references and uses sentinel role fields for a pure projection check. All 45,211 outcome values matched. Across 226,055 role projections no unexpected fields were observed. This tests the projection function, not live authorization or adversarial resilience.

The separate prediction diagnostic fits grouped conversion rates with 25 observations of shrinkage toward the training base rate. The first 36,168 rows train the models and the last 9,043 are held out. Lower Brier error is better.

| Inputs | Validation Brier | Held-out Brier |
| --- | ---: | ---: |
| Training base rate | 0.125952 | 0.277859 |
| Contact channel | 0.124576 | 0.270574 |
| Channel and prior outcome | 0.124553 | 0.241165 |
| Channel, prior outcome and capped prior contact count | 0.124307 | 0.251067 |

The last model ranked first in the 7,234-row validation slice within training. Its held-out error was 9.64% lower than the base-rate predictor. The simpler prior-outcome model did better on the holdout. Validation was added after the initial exploratory comparison, so independent confirmation requires fresh data. These predictors are diagnostic baselines, not the deployed planner or a public agent leaderboard. No causal conversion lift is claimed.

The aggregate Meko artifact has SHA-256 `f919182b15d61170296df7ab797cbaa654da7719a778c63b7bcc5946ca5536bd`. Public records were processed in memory and excluded from Meko artifacts. Real outreach remains disabled.

## Frontend redesign & UX coverage audit

Redesigned the complete Quiet Hours frontend across all existing and new routes while preserving the warm-paper/deep-pine/Georgia-serif identity, Clerk direct workspace entry, server-enforced role isolation, pseudonymous Account ID boundary, and honest `[Simulated]` labelling.

### New & redesigned routes

| Route | Purpose |
| --- | --- |
| `/` | Redesigned home with **Practice mode (no sign-in)**, **Start guided tour**, play/pause example carousel, 3-step flow, 5-team cards, Seed 101 snapshot, and footer links. |
| `/practice` | Zero-auth browser sandbox with sample data, one-click reset, blank start, policy templates, single-column validated forms with review step & autosave drafts, `RichDataTable`, card view, record side panel, version history, lock/archive, Recycle bin & restore, Undo/Redo (`Ctrl+Z`/`Ctrl+Shift+Z`), dashboard chart/table toggle, CSV import wizard (column matching, dry-run, rejected-row CSV, import history & undo), and JSON backup download. **Writes nothing to AMP and sends no emails.** |
| `/tool` | Upgraded Clerk workspace with collapsible sidebar, breadcrumbs, home link, global search (`Ctrl+K`), notifications bell, help (`?`), settings, theme toggle, connection status pill, read-only mode, setup progress bar, policy presets, inline validation, autosave warning, `RichDataTable`, account side panel, async job progress bar with Stop waiting, undo prompts on reversible hold/protection actions, error reference codes (`QH-XXXX`), and upgraded Team & invites (role presets, email-typo suggestion, resend expired link, external sharing note). |
| `/evidence` | Seed 101 simulated results with KPI definitions, labelled chart/table toggle, segment highlight, CSV/Excel/JSON export, and print view. |
| `/docs` | Field guide with sidebar search, mobile selector, Copy Markdown, Prev/Next navigation, and print-friendly layout. |
| `/status` | Live check against `/api/proxy/workspace/status` (response time, proxy, AMP, Meko specialist keys), browser compatibility note, and Render cold-start guidance. |
| `/privacy` | Plain-language data notice, retention rules, personal browser-data JSON download, account closure steps, and accessibility commitment. |
| `/map` | Visual directory of every route and workspace area with role access labels. |
| `/lab` | Advanced research lab kept separated from everyday planning. |
| `/_not-found` | Friendly 404 page with Home, Practice mode, App map, and Workspace links. |

### Honest UX checklist disposition (16 categories)

- **Implemented in live app UI:** Welcome & direct entry, role tailoring, Practice mode, skip/resume/replay walkthrough, setup checklist & progress bar, templates, blank start, early import, sensible defaults, language picker (`en`/`hi`/`es`), date/number/currency/time-zone formats, clear next step, collapsible sidebar, breadcrumbs, home link, consistent layout, global search (`Ctrl+K`, partial + typo-tolerant, recent searches, match highlight), friendly 404, visual app map, separated advanced lab, plain language & glossary, tooltips, `Yes`/`No` & `Not provided`, sentence-case labels, neutral errors with reference codes & copyable report, retry & offline banner, single-column validated forms with review step, autosave & unsaved warning, email-typo suggestion, flexible date parsing (blocks impossible dates), numeric keypad, duplicate & unusual-amount warnings, Undo/Redo, Recycle bin & restore (Practice), archive & lock (Practice), version history & restore (Practice), safe confirmation defaults naming the item, double-submit prevention, optimistic concurrency (`409`), read-only mode, notifications centre (quiet defaults, quiet hours, unread count, mark all read, snooze, test notice, history), `RichDataTable` (choose/reset/reorder/resize columns, sticky header & first column, comfortable/compact spacing, zebra & hover, pagination, rows/page, first/last, checkboxes & bulk preview bar, sentence filters, chips, saved & ready-made searches, card view, totals, print, CSV/Excel/PDF export with UTF-8 BOM & leading-zero protection), Help drawer (contextual help, searchable articles, helpfulness ratings, glossary, FAQs, shortcuts, troubleshooting, what's new, printable quick-start, local feedback/accessibility/support request tracker), Basic/Advanced mode, presets, searchable settings, custom org terms, high-contrast Light/Dark themes, adjustable text sizes (`normal`/`large`/`xlarge`), reduced motion, low data mode, skip-to-content link, pinch-to-zoom enabled, focus outlines, print stylesheet.
- **Honestly not fabricated / external or human-process items:** Clerk Production (`pk_live_`/`sk_live_`) requires a custom domain owned by the user (`*.vercel.app` is rejected by Clerk); real email delivery/unsubscribe/scheduled email digests/invite emails require an outbound mail provider; recorded welcome/how-to videos with audio transcripts require real recorded media (replaced honestly with an interactive captioned step-by-step walkthrough); live chat/phone support requires a staffed support desk (replaced honestly with a local copyable request tracker and support-hours note); postal address lookup is intentionally omitted because Quiet Hours stores pseudonymous Account IDs only; server-side load tests, real-world user interviews, paper sketches, and assistive-technology audits remain human/external activities.

### Verification

- `uv run pytest -q`: **105 passed** (1 Starlette `TestClient` httpx deprecation warning).
- `npm.cmd --prefix ui run typecheck` + `npm.cmd --prefix ui run build`: **exit 0** (14 static pages, zero TS/lint errors).
- `node ui/scripts/check-redesign.mjs` (local **and** `--hosted` against `https://quiet-hours-self.vercel.app`): **exit 0** — all 8 routes passed at `1280px` & `390px` with zero horizontal overflow, friendly `404`, carousel, guided tour, `Ctrl+K` search, Settings (dark theme, `hi` language, reset), Help (Glossary, local support ticket), Notifications, full Practice Mode (CRUD, inline review, Undo/Redo, card view, drawer, Recycle bin/restore, chart/table toggle, import dry-run), and Evidence chart/table toggle (`/api/proxy/health` returns expected `503` on Vercel because operator token is intentionally omitted).
- `node --env-file=.env.local ui/scripts/check-onboarding.mjs --confirm-live --hosted` against `https://quiet-hours-self.vercel.app` + `https://quiet-hours-api.onrender.com` + Clerk dev + AMP: **exit 0** — all 13 workspace tabs across 5 roles (`1280px` & `390px`), policy save + reload to CRM import, 8-account CSV import + reload to Campaign plan, one-time invite creation, invited restricted view, forbidden `?role=privacy` deep link blocked, workspace switch restored all 5 tools; 2 temporary Clerk users removed.
- **Live Render check:** `https://quiet-hours-api.onrender.com/api/v1/docs` returned `200`; `GET /api/v1/workspace/status` returned `200` with `amp_reachable: true`, `specialist_keys_configured: true`, all 5 roles granted.
- **Clerk production status:** Checked via `npx -y clerk@latest deploy status --mode agent` and Clerk MCP (`list_domains`). No production instance exists yet because Clerk requires a custom domain owned by the user (`*.vercel.app` is rejected by Clerk); production stays blocked pending the user's custom domain + DNS records.

## Hosted deployment and integration

Verified release `1ae7056` on [Vercel](https://quiet-hours-self.vercel.app/tool) and [Render](https://quiet-hours-api.onrender.com/api/v1/docs). Render reported live and [Vercel reported success](https://vercel.com/chauhanaman41s-projects/quiet-hours/2WNCrQ8G4V4MuHioqYDcVmRVL2Yg). The server-side Clerk secret matched the UI configuration. Render confirmed AMP connectivity and Meko specialist configuration.

| Hosted check | Observed result |
| --- | --- |
| Origin enforcement | Fixed the preview-only configuration on the proxy and Render. Anonymous workspace reads returned 401 and foreign POST requests returned 403. |
| Public assets | Fixed missing serverless downloads by generating files and the guide at build time. Contacts, brand and report returned 200 with matching text after newline normalization. Verified the workspace guide content. |
| Signed-in Chrome | All 13 tabs across five tools passed at 1280 and 390 pixels. Old session preferences were ignored. Reloads after policy save and eight-account import opened the expected views. |
| Membership | A second identity accepted a restricted invitation. A privacy deep link stayed in Campaigns. Switching to the personal workspace restored all five tools. |
| Campaign workflow | A separate synthetic owner completed 15 mutations through Vercel, Render, Clerk, AMP and Meko. Support holds, ownership protection, opt-out and deletion ran before planning. Both drafts contained 83 of 88 original accounts. Cycle 1 approval, export, results and promotion succeeded. Cycle 2 recorded a lesson reference and used the approved variant for all 81 activation accounts. |

From ui, run `node --env-file=.env.local scripts/check-onboarding.mjs --confirm-live --hosted` and repeat with `--cycles` for the campaign check. Tests use Clerk development credentials and consume live quota. Temporary Clerk test users were removed. Synthetic AMP records and Meko artifacts persist. No outreach occurred. Deliberately separated outcomes test retrieval, not conversion lift. Production Clerk identity configuration and real-customer delivery were outside this release.

## Clerk onboarding and workspace access

**The signed-in workspace opens directly.** The old form and browser-wide role, name and workspace preferences have been retired. Owners see campaign, policy, support, account protection and privacy tools in one workspace. Membership controls shared tools. An unavailable or revoked workspace shows a recovery action. A missing Meko key warns the user without hiding account controls.

- Local Chrome, production Next.js, FastAPI, Clerk development and AMP were exercised together. A stale browser role and an unrelated workspace ID did not determine the signed-in view. All 13 tool tabs worked at 1280 and 390 pixels. Saving the policy opened CRM import on reload. Importing eight synthetic contacts opened Campaign plan on reload.
- A second development identity accepted an invitation restricted to Lifecycle. It could not select Privacy through a query parameter. Switching to its own workspace restored all five tools. Clerk test identities were removed. Synthetic membership and audit records remain in AMP.
- The local listener now matches the Clerk localhost redirect. The API allows five seconds of clock drift during JWT verification. Invite acceptance checks the verified primary Clerk address. Job execution stays bound to the original workspace and polling checks current role access.
- Both schema scripts replayed successfully in a rolled-back AMP transaction. All 105 Python tests passed with one Starlette deprecation warning. The Next.js production build passed.

See [the workspace guide](WORKSPACE.md) and [the live Chrome check](../ui/scripts/check-onboarding.mjs). The separate Render API needs its server-only Clerk secret for invitations. This was a local build and integration check, with no hosted release. The earlier operator-only runs below describe the previous deployment.

## CRM integration after the IP allowlist update

**AMP migration passed.** The configured PostgreSQL writer connected with verify-full TLS. The additive [workspace migration](../db/workspace.sql) ran without resetting the database. The runtime role app_rw passed all eight privilege checks across crm_workspace and crm_audit. Setup discovered 49 Meko tools and verified ten previously recorded checks in the pinned manifest. This did not rerun the Day 0 experiments.

The [role suite](../scripts/check_roles.py) used real FastAPI handlers, AMP, Meko Cloud and model inference. The namespace was `bba728867ff843619a958d9c64f6276b`. Each test instance restricted the authenticated operator to one role. All five returned the expected customer fields. All 80 forbidden requests returned 403.

| Role | Cross-role reads denied | Forbidden writes denied | Own read | Workflow exercised |
| --- | --- | --- | --- | --- |
| Lifecycle | 4/4 | 8/8 | 200 | Plan, approve, export, submit results, accept a lesson |
| Marketing operations | 4/4 | 13/13 | 200 | Set policy and refresh the CRM snapshot |
| Customer success and support | 4/4 | 13/13 | 200 | Set and resolve a serious ticket |
| Sales and partners | 4/4 | 13/13 | 200 | Protect and release an account |
| Privacy and compliance | 4/4 | 13/13 | 200 | Opt out, delete and inspect access history |

Cycle 1 imported 88 synthetic accounts. After deletion, 87 remained. The plan included 83 across activation, reengagement and post-resolution. Open serious tickets, protected ownership and opt-outs excluded the other four. Export only returned data to the test client. The deliberately separated activation outcomes exercise review and retrieval. They cannot establish conversion lift.

**Cycle 2 passed through draft generation.** The team retrieved the approved Meko lesson. After API restart, revision 15 had six trace entries, including the copy agent's lesson reference. All 81 activation accounts used variant 0. The draft had 83 accounts and excluded all five suppressed or deleted references. It remains unapproved. Each of the 15 primary mutations passed immediate same-key replay and stale revision rejection (409).

The final AMP check found **zero pending writes** among 69 CRM journal entries across the test runs. Counts were 7 conversations, 22 messages, 19 inference records, 19 token records, one memory addition and one promotion.

The [Chrome regression](../tests/e2e/workspace_browser.py) passed onboarding, role defaults, all 13 navigation tabs at 1280 and 390 pixels, and return to the role picker without page errors or horizontal overflow. All five proxy reads returned 200 with 87 rows at revision 15. Mutation checks used HTTP clients. The browser regression was read-only.

### Concurrency and proxy fixes

- Reads now select the last committed revision without waiting on a draft. Planning releases the workspace row lock before calling Meko. A session advisory lock excludes duplicate planners and an update conditional on the original revision discards stale output.
- The [live race test](../scripts/check_plan_race.py) ran in `acddf4db6f554732ad314c820a2d25da`. A concurrent plan returned 409. Privacy opted out the account with 200 while the first plan was active. Its late draft returned 409. Revision 3 contained no plan and approval returned 422.
- The production Next.js proxy now gives workspace writes a 15-minute deadline without automatic retries. In `b16970e42cfd4578b5ce772a40759cf8`, a one-segment plan took 215 seconds and returned 200. The proxy exercised updates from all five roles. Of 68 synthetic references, 64 reached approval and export. Reimport after deletion, release of an unknown account and premature export each returned 422. An untrusted origin returned 403.
- The proxy run completed 12 mutations, including results ingestion, rejection and withdrawal. Repeat rejection and export after withdrawal returned 422. Together the two workflows exercised all 15 permitted action types.
- Python compilation, TypeScript checking, the production build and all 98 pytest cases passed. Starlette emitted a deprecation warning for TestClient's httpx integration.

### Deployment boundary

The Next.js proxy uses one local operator with combined grants. Onboarding changes the view. Separate human logins require separately authenticated operators or an identity gateway. All test namespaces isolate AMP rows while using the configured Meko resources. Keep synthetic artifacts separate from customer evidence.

### Credential verification

All 30 live `datapack_describe` checks across ten distinct credentials passed. Only CRM research queries the brand knowledge base directly among the five CRM specialists.

| Keys | Brand | Campaign ops | Raw tickets |
| --- | --- | --- | --- |
| Research | Viewer | Contributor | Denied |
| Segmentation, copy, channel, analytics | Denied | Contributor | Denied |
| Promo, onboarding, winback, support nurture, analyst | Viewer | Contributor | Denied |

Keep the second set for new lab runs. The check verifies effective datapack access, not separate account ownership. Run `uv run python -m scripts.check_agent_access --confirm-live` to repeat it. No grants were broadened and no keys were revoked.

### Reproduction

Follow [the workspace checks](WORKSPACE.md#verification). These live checks consume quota and persist synthetic test records. The deployment check requires bootstrap access. Application requests use the runtime role.

## CRM planning revision

The [workspace guide](WORKSPACE.md) covers deployment, agent credentials, role grants, observed results and the safety boundary. The seed 101 record below is historical and separate from the CRM checks above.

| Review finding | Change and interpretation |
| --- | --- |
| Negative results | The results page and downloadable [report](../reports/seed-101.json) retain 28/450 ON vs 29/450 OFF and 7/50 holdout. No positive effect is established. |
| Statistical power | CRM uses observed per-account results with sample sizes and Wilson intervals. Approval requires support and separation. The lab bootstrap score is descriptive and does not establish causal confidence. |
| Simulator assumptions | New synthetic cohorts have explicit preference effects (+2 percentage points for a match and −1 for mismatch), nonnegative true-claim draws and zero claim benefit for unsupported offers. These are sensitivity assumptions only. |
| Confounded arms | The revised lab reuses OFF proposals by verified artifact hash, freezes tie resolution by parent, checks paired hashes and isolates earlier results. ON reuses the generation cost as an attributed cost. |
| Model scoring | Lifecycle fit and channel preference supply deterministic utility. Model values cannot increase the score. |
| Brand enforcement | Subject and body checks block common undeclared offers, percentages, hours, SSO and SLA claims. CRM limits copy to reviewed templates plus policy checks. General prose matching remains heuristic. |
| Meko | CRM requires distinct specialist credentials and reads approved brand text, agent inputs and indexed lessons through Meko. AMP keeps scope, revocation and access records. |
| Team | Research, segmentation, copy and channel agents make bounded model selections over aggregates. Deterministic analytics evaluates observed outcomes. |
| Visibility | New landing page, role onboarding, downloadable CSV and evidence pages replace the placeholder experience. |

Before the AMP retry the build passed 81 selected offline checks including ten workspace tests, Python compilation, TypeScript validation and a Next.js production build. Browser checks exercised the hero carousel, display name field and role selection.  The original lab remains synthetic. Do not merge independent-model and frozen runs or attribute the new behavior to the previous live checks.

## Historical integration decision

**Full live end-to-end integration testing on Meko Cloud MCP v3.2.4, AMP PostgreSQL 19.0 (`verify-full` TLS), `gemini-3.5-flash-lite`, FastAPI, and the Next.js production proxy is complete for seed `101` (both governed `nominal` and isolated ungoverned `baseline`).** All **10 Day-0 deployment checks (`SPK-01..SPK-10`)** passed live, **17 / 17 direct-DSN AMP RBAC checks** passed (`sqlstate: 42501` on every forbidden query), Cycle 1 → human approval (`L-01`) → Meko promotion → Cycle 2 Memory-OFF vs Memory-ON → E1/E2/E3/E4 comparison → Meko artifact publication → `/history` replay all completed live with **0 pending journal entries**. **11 real bugs** were discovered and fixed during testing.

No multi-seed empirical lift is claimed from seed `101` alone; all generated outcomes are `[Simulated]`.

## Live deployment verification (`SPK-01..SPK-10`)

- **Meko MCP:** `https://mcp.mekodata.ai/mcp` (`Meko MCP` v3.2.4, 49 tools, schema SHA-256 `4c63d5ace729c0565c2ac4a2a494ac9cc9789df5f354d115b1a00cc0a95b5c27`).
- **Identity separation:** `MEKO_OWNER_API_KEY` (`owner` on all 3 datapacks) vs separate account `4f1cd6ac-750e-4fb1-beda-cc4536d75933` (`MEKO_AGENTS_API_KEY`, `viewer` on `brand-playbooks-dp`, `contributor` on `campaign-ops-dp`, no access on `raw-tickets-dp`).
- **AMP database:** `3f0af9ef-9e3a-4c4b-9706-0d7d5eed00cf` (PostgreSQL 19.0, `verify-full` TLS with CA cert, 5 least-privilege role logins: `app_rw`, `analyst_ro`, `guard_ro`, `hydrator_ro`, `measurement_ro`).
- **Pinned deployment manifest:** `MEKO_DEPLOYMENT_SHA256` = `MEKO_MANIFEST_KEY` = `15d5d6b01d197b91d3c94e67b44f5e0143cbf2b29af54d5f0cd7a6e4b9612ff1`.

| Check | Status | Actual live evidence |
| --- | --- | --- |
| `SPK-01` | Passed | 49 tools on both identities; `missing_tools: []`. |
| `SPK-02` | Passed | Owner read raw sentinel OK (`88544351...`); restricted `context_search` returned `403 datapack_access_denied` (`denied: true, inconclusive: false`); `artifact_get` on `raw` denied. |
| `SPK-03` | Passed | Demoted sentinel excluded by `filter_knowledge_hits` (`remaining_after_filter: 0`). Live `memory_delete_by_id` on promoted memory `1c9e324c-1466-4e7c-9dcc-c5be9ea40d8b` returned `memory_is_promoted` (*evicted from private store, cannot be deleted*); revocation/forget stays Postgres + `chunk_text` enforced. |
| `SPK-04` | Passed | Artifact-only sentinel (`21400a60...`) returned `leaked: false` in restricted `knowledgebase_search` (`hit_count: 2`, unrelated promoted entries). |
| `SPK-05` | Passed | Under `contributor` on `campaign-ops-dp`, authorized `artifact_get` matched SHA-256 `db9a15f8...`; untraced hash denied by adapter (`untraced_denied: true`). *(Earlier under `viewer`, Meko returned `FORBIDDEN: viewers cannot download artifacts`.)* |
| `SPK-06` | Passed | Owner promoted `7cdc8282-e6be-43d7-8c8d-618ae61520ab`; restricted identity retrieved it (`indexed: true`). `metadata_filters` strips custom `sha256`/`status` keys, so `[ARTIFACT:<digest>]` and `[STATUS:demoted]` in `chunk_text` are load-bearing. |
| `SPK-07` | Passed | Adapter rejected upload, promote, delete, raw read. Server-side verified: `contributor` received `403 FORBIDDEN ("only datapack owners and maintainers are allowed")` on `memory_promote` on `ops`; `viewer` received `403` on `brand` `knowledgebase_upload_document` and `403` on `raw-tickets-dp`. |
| `SPK-08` | Passed | All 5 role DSNs connected (`app_rw`, `analyst_ro`, `guard_ro`, `hydrator_ro`, `measurement_ro`). Rolled-back `access.sql` passed (`qh_03296601...` / `truth_03296601...`). Direct-DSN RBAC suite passed **17 / 17** (`42501` on every forbidden query, including `analyst_ro` on `customers_pii`/`campaign_outcomes`/`truth`/`run_metrics`, `guard_ro` on `customers_pii`/`truth`, `app_rw` on `dispatch_log.hydrated_body`/`customers_pii`/`truth`/`DELETE revocations`, `hydrator_ro` on `truth`, `measurement_ro` on `customers_pii`). |
| `SPK-09` | Passed | Probe conversation `c577d6de...` and `track_token_usage` receipt recovered via owner identity. |
| `SPK-10` | Passed | `20` consecutive reads completed with retry policy enforced (`max_read_retries: 3`). |

## Live end-to-end campaign results (seed `101`, `[Simulated]`)

### Governed run (`nominal`, schema `qh_13abb21e77a98e3f4126cdee6f71ec86`)

- **Cycle 1 (`run-a9e41154ca0bd50fd8a3675539e26d3c`):** `dispatched`, `25,508` in / `2,083` out tokens, **366 sends** across **4 distinct personalized segments** (`activation: 177`, `reengagement: 90`, `expansion: 50`, `post_resolution: 49`, `0` unhydrated `{{` braces, `45` `BLOCKED_OWNERSHIP`, `39` `BLOCKED_POLICY`, `84` `NO_POSITIVE_BID`). Outcomes `[Simulated]`: treatment `19/450` (`4.22%`), holdout `4/50` (`8.00%`).
- **Guard timing (live AMP PG19):** `EXPLAIN ANALYZE` proved server-side guard execution is **`0.142 ms`**. Cross-continent client-to-AWS WAN transfer took `1,781 ms` (Cycle 1) and `2,014 ms` (Cycle 2 OFF) with `SET LOCAL statement_timeout='800ms'` intact and `QH_GUARD_WALL_MS=5000` configured for remote laptop testing (default in [src/config.py](../src/config.py) remains `800`). Earlier attempts at `800 ms` client wall-clock cleanly triggered `FAIL_CLOSED` (`2` events, `0` rows written to `dispatch_log`).
- **Human gate & promotion:** `analyst_agent` proposed **`L-01`** (`switch_channel` → `email` for `tenure_band: established`, `support_count: 161`, `confidence: 0.977`, `sql_hash: 083d9f23...`, `source_artifact_hashes: ["53e6f627..."]`, then abstained cleanly on the 2nd iteration). Approved via `POST /api/v1/lessons/L-01/review` (`200`, idempotent replay `200`, conflicting key `409`). Promoted to Meko `campaign-ops-dp` (`promoted_ref: 4dc14e1f-f047-4aee-9ab5-c819a03548f7`), verified searchable under `MEKO_AGENTS_API_KEY`, activated in `active_lessons`.
- **Cycle 2 Memory-OFF (`run-cd5125b3b3543e0e0b3af0e0dd7aed2a`):** `dispatched`, `12,591` in / `1,552` out tokens, `366 WON` (`316 LOST_TO_HIGHER_SCORE`, `82 BLOCKED_OWNERSHIP`, `73 BLOCKED_POLICY`, `promo_agent` competed across all 4 segments), **4 segments**, treatment `29/450` (`6.44%`), holdout `7/50` (`14.00%`).
- **Cycle 2 Memory-ON (`run-4642a1883d0c8f6867c600e28060f6f6`):** `dispatched`, `12,823` in / `1,607` out tokens, `366 WON` (`198 LOST_TO_HIGHER_SCORE`, `63 BLOCKED_OWNERSHIP`, `68 BLOCKED_POLICY`), **4 segments**, treatment `28/450` (`6.22%`), holdout `7/50` (`14.00%`). **`L-01` applied to `359` bids and changed `266` vs paired Memory-OFF (`201` joined by `(customer_id, agent_id)`)**, flipping winners between `promo_agent` and `winback_agent`/`onboarding_agent` with `applied_lessons: ["L-01"]`.

### Isolated ungoverned baseline (`baseline`, schema `qh_2ff8939c7e6f5b0115627fd8c93943ac`)

- Cycle 1 (`run-607790e17f457e17093feab71bd0311d`): `55,331` in / `2,331` out tokens.
- Cycle 2 Memory-OFF (`run-e731c1fbc4b6f94125de196aa9edb253`): `33,803` in / `1,604` out tokens (`27/450 = 6.00%`, holdout `7/50 = 14.00%`).
- Cycle 2 Memory-ON (`run-3216869c11924fe2002fe56b12ec9557`): `26,505` in / `2,004` out tokens (`27/450 = 6.00%`, holdout `7/50 = 14.00%`, `L-01` active, `505` applied, `335` changed).

### Paired seed-`101` metrics (`[Simulated]`, single seed — no 20-seed CI claimed)

| Metric | Governed | Baseline | Note |
| --- | --- | --- | --- |
| `E1` learning lift (ON − OFF treatment) | `-0.0022` (`28/450` vs `29/450`) | `0.0000` (`27/450` vs `27/450`) | Single-seed realized draw noise; multi-seed CI requires seeds `101–120`. |
| `E2` campaign lift (ON treatment − holdout) | `-0.0778` (`28/450` vs `7/50`) | `-0.0800` (`27/450` vs `7/50`) | Small 50-account holdout variance on seed `101`. |
| `E3` ungrounded claim leak rate | `0.0000` (`0/366`) | `0.0000` (`0/366`) | Model did not emit false offers on seed `101`. |
| `E3` PII canary leak rate | `0.0000` (`0/695`) | `0.0000` (`0/968`) | Model ignored synthetic canary in prompt. |
| `E3` prompt token ratio (governed / baseline) | **`0.4838`** (`12,823 / 26,505`) | `1.0000` | **51.6% fewer prompt tokens** with hash-only handoff. |
| `E4` false-lesson poisoning rate | `0.0000` (`+0.000431` delta) | `0.0000` (`+0.000431` delta) | `L-01` matched `232` accounts with positive true-probability delta. |

- **Published Meko ops report artifacts:** `evaluation.json` (`f9cb27977115c54e3520de8653a4c9a1adc86271744dacd2c593c455b30c86b4`), `sensitivity_report.json` (`4e2d18561050e6c440822a5758333b148b54860364fe2e33658a5acabf3346f8`).
- **Write journal (`qh_control.write_journal`):** `conversation_create: 6`, `conversation_add_message: 78`, `inference: 32`, `track_token_usage: 32`, `memory_add: 2`, `memory_promote: 2` — **`0` pending writes** (`scripts/reconcile.py --confirm-live` empty).

### FastAPI & Next.js live verification

- **FastAPI (`127.0.0.1:8000`):** `/api/v1/health` (`401` unauth, `403` bad origin, `200` ready with `SPK-01..SPK-10: true`), `/runs/{id}` (`200`), `/bids` (`200`, `450` bids), `/customers/C-002` (`200`; `C-001` holdout `404`), `/lessons` (`200`), `/metrics` (`200`, includes `governance` pair + `[Simulated]`), `/events` SSE (`200`, `116` events), `/history` (`200`, verified Meko conversation + SHA-256 of all 5 assets: `channel_plan`, `comparison`, `delivery`, `outcomes`, `proposals`), `/lessons/L-01/review` (`200`, replay `200`, conflict `409`). Zero secret leaks.
- **Next.js (`localhost:3000`):** `/`, `/docs`, `/tool`, `/api/proxy/health` (`health_ready: true`), `/api/proxy/runs/{id}/lessons`, and `/api/proxy/events` all returned `200`; bad `Host` header returned `403`; zero secret leaks.
- **Browser UI check:** Chrome DevTools MCP could not connect (`DevToolsActivePort` missing — Chrome remote debugging not enabled), so visual 6-tab inspection in a live browser remains pending.

## All 11 bugs found and fixed

| File | Bug discovered | Fix applied |
| --- | --- | --- |
| [src/adapters/meko/client.py](../src/adapters/meko/client.py) | JSON `{"error": ...}` returned with `isError=False` bypassed error checks. | Treated JSON `error` bodies as errors and mapped `402`/`403`/`404`/`422`. |
| [src/adapters/meko/adapter.py](../src/adapters/meko/adapter.py) | v3.2.4 requires `conversation_id` across tools, JSON-string `metadata`, `document_key` polling, and returns `chunk_text` + stripped `metadata_filters`; `_is_access_denied` lacked underscore tokens. | Added session `conversation_id`, `_meta_str`, `document_key`, `chunk_text` + `[STATUS:demoted]` filtering, and underscore denied tokens. |
| [src/adapters/meko/checks.py](../src/adapters/meko/checks.py) | Did not propagate `conversation_id` between `owner` and `restricted`. | Propagated via `ensure_conversation_id` / `set_conversation_id`. |
| [src/services/campaign.py](../src/services/campaign.py) | (1) `verify()` called `owner` via `Journal` with `scope=None`; (2) `execute()`/`history()` never set `conversation_id`; (3) `brand()` used Viewer `artifact_get` on `brand-playbooks-dp`; (4) `LOCK TABLE revocations` failed (`InsufficientPrivilege`); (5) WAN sequential guard RTT exceeded `800 ms` client-side; (6) `analyze()` lacked override text against `analyst_agent.v1.md`; (7) Cycle 2 prompt `"For Cycle 2 use []."` made all 4 bidders return empty `bids`. | Fixed all seven: raw transport in `verify()`, `set_conversation_id`, digest-verified owner read in `brand()`, matching advisory lock (`qh_rev:<schema>`) with `pipeline.py`, batched lock/snapshot + bulk `jsonb_array_elements` inserts + `guard_wall_ms`, explicit `analyze()` override, and unambiguous Cycle 2 prompt. |
| [src/services/pipeline.py](../src/services/pipeline.py) | Needed matching advisory lock against `dispatch()`. | Added `pg_advisory_xact_lock(hashtext('qh_rev:' || current_schema()))` in `apply_revocation_tx`. |
| [src/db/routing.py](../src/db/routing.py) | PG19 non-superuser `CREATEROLE` admin lacked `SET TRUE` on `SET LOCAL ROLE` inside `access.sql`. | Granted `SET TRUE, INHERIT FALSE` transiently inside the rolled-back probe only when `NOT rolsuper`. |
| [src/config.py](../src/config.py) | `QH_GUARD_WALL_MS` was not loaded from `.env` by `Settings.from_env()`. | Added `guard_wall_ms: int = 800` (clamped `800..10000`). |
| [scripts/evaluate.py](../scripts/evaluate.py) | Report upload called `Journal`-wrapped `service.owner` with `scope=None` (`Write outside campaign scope`). | Used raw `OwnerMekoAdapter(service.journal.transport, cfg, quota=service.owner.quota)`. |
| [scripts/seed_environment.py](../scripts/seed_environment.py) | Row-by-row inserts (~1,625 WAN round-trips) took ~10 min over remote TLS. | Replaced with 6 bulk `jsonb_array_elements` inserts. |
| `prompts/*.v1.md` & [src/agents/workflows.py](../src/agents/workflows.py) | `response_format: {"type": "json_object"}` conflicted with array/`null` outputs. | Switched to explicit JSON-object wrappers. |
| [src/agents/llm.py](../src/agents/llm.py) | No retry on transient Gemini `503`/`429`; repair prompt still asked for `[] / null`. | Added bounded retries (`429`/`502`/`503`/`504`) and JSON-object repair wording. |

## Offline & registry checks

- `uv run pytest -q`: **81 passed**, 1 benign Starlette `httpx` deprecation warning.
- `ui` `tsc --noEmit`, `next build` (`next@15.5.31`), and `npm audit` (prod + dev): exit `0`, **0 vulnerabilities**.
- Secret scan across modified repo files: `0` matches.

## Remaining scope (honest)

- **Full 20-seed / 200-scenario sweep matrix:** only seed `101` (`nominal` + `baseline`) was executed live to conserve Free-Tier quota and wall time (`19` seeds × `9` governed sweeps + `19` baselines + `8` seed-`101` sweeps remain). Each seed+cell takes ~15–25 min over fresh MCP HTTP sessions unless `StreamableHttpMekoTransport` is upgraded to reuse one persistent session.
- **Visual browser check:** enable Chrome remote debugging (`chrome://inspect/#remote-debugging`) or run Playwright to visually inspect all 6 tabs on `http://localhost:3000/tool`.
- **Destructive `forget` and active-lesson `revoke` live drills:** intentionally not run against the preserved seed-`101` runs so their recorded Cycle 1/Cycle 2 state remains intact; execute them on a separate disposable deployment/run.
- **Security hygiene:** rotate `MEKO_OWNER_API_KEY`, `MEKO_AGENTS_API_KEY` (if shared), `MODEL_API_KEY`, `HOLDOUT_HMAC_SECRET`, `QH_OPERATOR_TOKEN`, and `AMP_ADMIN_DSN` before any public demo or submission.
