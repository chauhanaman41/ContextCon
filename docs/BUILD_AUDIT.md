# Quiet Hours implementation audit

## Decision

The original build returned 503 unconditionally from five campaign endpoints. Run creation, planning, delivery, analysis and comparison now invoke the campaign service. The dashboard invokes those stages and exposes results. This is a candidate for integration testing. No operational campaign or conversion lift has been verified.

## Challenge assessment

| Requirement | Implementation and evidence | Remaining acceptance test |
| --- | --- | --- |
| Synthetic data and brand kit | Generator supplies 500 accounts, support events, preferences, a holdout and four sample brand documents. The seeder uploads content and verifies artifact bytes. | Verify indexing, the private manifest, 450 treatment and 50 holdout rows in AMP. |
| Shared customer context | The ops datapack contains the aggregate customer snapshot and versioned brand context. The canonical kit is kept in brand and raw tickets in raw. AMP retains identity bindings. Both cycles look up the shared preferences index. | Match the context digest in all bidder traces. Check that the analyst evidence links to the same context and no raw ticket or contact field enters model inputs. |
| Multi-agent coordination | Four bidders work on eligible lifecycle segments. The fifth agent selects up to two supported channel lessons, one per tenure band. The service validates, expands and ranks bids, with an AMP decision ledger. | Verify five agent identities in the trace and inspect blocked bids, budget and tie-breaks. |
| Learning | Cycle 1 treatment outcomes are grouped by tenure, channel, agent and tier. Human approval permits publication at comparison time. ON verifies promotion and applies the rule. OFF omits lessons. | Verify at least one changed decision with its matching rule, source evidence and paired OFF bid. An applied count alone can include an unchanged channel. |
| Assets and personalization | Activation, expansion, reengagement and post-resolution segments have separate eligibility rules. The plan requires distinct personalized copy across at least three segments. The simulated sink requires at least three delivered segments. | Inspect hydrated messages through the authorized role, verify rendered values and compare channel-plan counts with dispatch records. |
| Governance | Explicit datapacks, restricted reads, trace membership, schema-scoped AMP, private evidence sets, revocation, token and origin checks. | Verify denial under real Viewer credentials, review ownership, timeout, concurrent retry and customer removal. |

## Changes

- [Campaign orchestration](../src/services/campaign.py) and [segment logic](../src/domain/campaign.py) connect the model, MCP, AMP and simulated outcomes. Run IDs and completed stage receipts make normal retries repeatable. A dispatch checkpoint precedes remote audit publication.
- [Meko adapter](../src/adapters/meko/adapter.py) now sends upload bytes after requesting a signed URL, supports already-uploaded responses and uses documented conversation, memory, search and usage fields. See [Meko MCP reference](https://docs.mekodata.ai/reference/mcp-server/).
- [Deployment checks](../src/adapters/meko/checks.py) now inspect Viewer tools, require known-hash denial, require the SQL probe and count completed quota reads. [Day zero](../scripts/day0_spike.py) publishes check evidence in the pinned manifest. The API verifies its hash, target and check results.
- [AMP migration](../db/migrations/001_core.sql) adds source references, segment and lesson fields, scoped deletion and missing dispatch read permissions. SQL checks advance to the final result set. The evaluator reads metrics using the authorized application role.
- [Dashboard](../ui/src/components/tool-console.tsx) wires controls for the campaign, inspection, review, comparison, revocation, verified history and cross-scenario forget. The proxy limits incoming origins. The Next.js server binds to loopback.

## Experiment and recovery changes

| Area | Implemented behavior | Evidence required during testing |
| --- | --- | --- |
| E1 and E2 | Both Cycle 2 children inherit the same Cycle 1 history and simulated date four days later. E1 compares treatment ON against OFF. E2 compares ON treatment against its holdout. A rejected, missing or unused rule produces no E1 estimate. | Verify 500 outcomes per run and inspect specific channel changes against OFF. Report abstention separately. |
| E3 | Compare governed ON and isolated baseline ON for each seed. The baseline shares synthetic turns and a Meko ops canary artifact, bypasses declared grounding and activates proposals only in its own schema. A synthetic address is masked during validation and restored only in baseline sink copy. | Recompute ungrounded sends divided by sends, canary sends divided by generated bids, and governed divided by baseline prompt tokens. Confirm no raw datapack access or baseline promotion. |
| E4 | Re-arbitrate matching accounts with each active rule removed individually. Apply policy and budget to alternatives. Compare mean modeled conversion probabilities using identical hidden truth. Nonpositive effects count as poisoning. | Inspect per-rule matched counts and effects. Undefined effects are excluded. Empty denominators return N/A. |
| Sensitivity | 20 seeds × nine governed settings plus 20 isolated nominal baselines gives 200 scenarios. Vary baseline probability, uplift, fatigue and exploration independently. Use grounded same-bidder alternate copy and record target and achieved winning exposure. | Check paired cohorts, missing counts and 95% bootstrap intervals. Sign and CI changes stay undefined when either setting has fewer than 20 valid seeds. |
| Recovery | Independent AMP journal entries precede conversation, message, memory, promotion, token and inference operations. Replay acknowledged results. Pause ambiguous writes. Dispatch commits before remote audit publication. Artifact uploads use content hashes. | Interrupt before and after acknowledgements, check restart behavior and verify a single charge, promotion and delivery. Verify the provider's upload deduplication behavior. |
| Customer deletion | One AMP transaction visits every registered scenario including seeded scenarios without runs. Delete linked records, prune support, demote below five, remove affected metrics and replay access, and retain an HMAC tombstone. New seeds replace excluded IDs. | Test repeat removal, concurrent writes, support 6→5→4, held-out customers, failure rollback and re-seeding. Use a dedicated single-owner tenant. |

New raw ticket and holdout artifacts use random references. Only the restricted AMP profile binds those references to a synthetic identity. Deletion removes the binding and invalidates the affected scenarios. It does not physically erase previously uploaded Meko objects or backups. Legacy artifacts containing explicit customer IDs need separate provider-side handling. Keep the tombstone HMAC secret stable. Use a fresh test deployment for this revision.

The analyst can propose one rule for each eligible tenure band. Review each proposal independently. The dashboard loads the next pending proposal first. Ties, insufficient support and analyst abstention are recorded without fabricating lessons. No approval is required when there is no candidate. The comparison still reports campaign outcomes. A completed matrix can contain unavailable metrics.

The guard writes the synthetic delivery batch with one SQL statement under the 800 ms deadline. A timeout rolls back delivery and records a failure event when AMP remains available. Verify latency and lock contention on the target AMP writer. The dashboard history route verifies conversation availability and artifact hashes before replay.

## Verification performed

- Python 3.12 compilation passed. The selected offline suite passed 71 checks with two model-related cases deselected. The API and adapter test module was excluded. New tests cover matrix uniqueness, missing denominators, paired sensitivity, synthetic canary filtering, grounded alternates, tombstone replacement, isolated scenario traversal, acknowledgement replay and uncertain writes.
- TypeScript validation and the Next.js 15.5.31 production build passed. The dependency override and lockfile now resolve PostCSS 8.5.35 from Next.js. No online registry audit was performed. The two previously reported advisories had no identifiers and their clearance remains unverified.
- No application API, MCP, model, live SQL, browser flow or live evaluator was tested. No credentials were changed. No empirical results, delivery success or uplift are claimed.

The offline verification commands from the project root are

```powershell
.venv\Scripts\python.exe -m compileall -q src scripts tests
.venv\Scripts\python.exe -m pytest -v tests/test_meko_contract.py tests/test_scaffold.py tests/unit/test_domain.py tests/unit/test_campaign.py tests/unit/test_services_agents_sim.py tests/unit/test_experiments.py -k 'not repair and not abstention'
ui\node_modules\.bin\tsc.cmd --noEmit --incremental false --project ui/tsconfig.json
npm.cmd --prefix ui run build
```

## Next phase — integration tests only

Use these commands only after live testing is authorized. The live steps create synthetic data, publish artifacts and consume Meko and inference quota. Schedule bounded batches. The full matrix can require 2,800 initial model calls before repairs, plus storage and MCP operations. Validate deployment capacity before the full run.

1. Configure a dedicated AMP writer, role logins, TLS verify-full, isolated datapacks, model access and operator credentials per [README](../README.md). Use a fresh schema pair for every tuple. Never reset a shared database. Bootstrap applies [control extensions](../db/control_extensions.sql) after the base registry. Use the admin DSN only for bootstrap and seeding.
2. Run `uv run python -m scripts.day0_spike --confirm-live --init-amp-probe --publish-manifest`. Inspect SPK-01 through SPK-10. Pin the fresh revision `003_experiments` digest and key as MEKO_DEPLOYMENT_SHA256 and MEKO_MANIFEST_KEY.
3. Start the backend and dashboard per README. Run `uv run python -m scripts.evaluate --confirm-live --advance --seeds 101 --cell nominal`. This seeds the missing scenario, creates or resumes its run and advances to review. Check brand indexing, trace membership, segment copy and channel plans. Use the printed run ID to review all supported proposals in the UI. Repeat the same command to complete both children.
4. Repeat with `--cell baseline` for the isolated synthetic comparator. Verify the pair in metrics and history. Exercise all six tabs, replay restrictions, denied access, revocation, concurrent retries, deadlines and reconciliation before scaling. Run removal tests in a separate disposable deployment because removal spans every scenario.
5. Use `uv run python -m scripts.evaluate` for the matrix preview. Use `--confirm-live --advance` with explicit seed and cell selections to advance the remaining scenarios. Use `--confirm-live` alone to aggregate all existing results and publish seed summaries, evaluation.json and sensitivity_report.json to Meko ops. Exit 2 indicates incomplete coverage and exit 3 indicates a pending write. A partial batch is expected to exit 2. Inspect each metric's valid count and conclusion suppression separately.
6. Accept the challenge only after inspecting three or more distinct delivered segments, shared context lineage, human approval and at least one traceable Cycle 2 decision changed by Cycle 1 evidence. Report observed effects even when zero or negative.

## Recovery drill

Run `uv run python -m scripts.reconcile --confirm-live` to inspect pending entries. Verify the operation against Meko or provider records before changing its disposition. Append `--key <operation-key>` with one of the following options, then resume the original stage.

- `--receipt '<verified JSON>'` records the remote identifier for a completed write. Use the actual conversation_id, memory_id, promoted_ref, message_id, usage_id or id as appropriate.
- `--confirmed-absent` permits a new attempt only after confirming the original did not commit.
- `--lost-inference '<verified JSON>'` accepts provider-confirmed input_tokens, output_tokens and a boolean repair_attempted for a completed call with lost output. The model abstains and the usage is retained.

Leave unresolved entries pending until confirmed. If abstention prevents three distinct messages, use a fresh experiment tuple and keep the failed attempt in the test record.
