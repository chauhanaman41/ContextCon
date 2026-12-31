# Quiet Hours technical design

## 1. Storage and identities

Follow [Meko bootstrap](MEKO.md) before running SQL. Apply [roles](../db/roles.sql) once with the authorized AMP admin. Assign separate non-owner login credentials externally. Use one dedicated AMP database. For each experiment, seed, sweep and governance variant derive a lowercase 32-hex SHA-256 prefix from their canonical tuple. Use qh_<prefix> and truth_<prefix> as the two schema names. Allocate fresh names per distinct tuple and reject collisions. Each pair contains Cycle 1 and its Cycle 2 children. Baseline uses its own pair. Freeze customer attributes and replay identical ticket events across comparisons.

Run psql -X -v ON_ERROR_STOP=1 against the designated AMP writer with -v ops=qh_<prefix> -v truth=truth_<prefix> and -f for the [migration](../db/migrations/001_core.sql), then the [access checks](../db/tests/access.sql). Replace both placeholders with actual validated names. Use transaction-local search_path set to the trusted scenario schema and pg_catalog. Qualify hidden tables with the truth schema. Resolve schemas server-side from the authenticated run registry. Shared roles require fixed queries and trusted routing. Schema separation supports experimental isolation within a single tenant.

Use app_rw for orchestration including arbitration and event writes. Owner-only maintenance handles seeding, truth schema writes and forgetting. Analyst reads treatment_analysis only via fixed parameterized queries. Guard and hydrator use their dedicated read roles. Measurement reads hidden truth via measurement_ro and sends metrics to orchestration for persistence. No generated SQL. Use owner-rights security-barrier views with explicit projections, no public schema creation, no agent database credentials. [PostgreSQL view permissions](https://www.postgresql.org/docs/current/sql-createview.html).

## 2. Contracts

Validate [bid proposals](../contracts/bid_schema.json) and [internal lesson records](../contracts/learning_schema.json) as Draft 2020-12 with format checking. Reject unknown keys and invalid IDs before persistence. Bind agent_id to the caller. Bidder returns zero or one proposal per cohort, using empty array for abstention. The server fans proposals out to treatment customers, assigns marketing category, UTC timestamps, run ID and BID- plus uppercase SHA-256 of canonical [run,customer,agent]. Derive cost from FR-05. Hash the subject/body object for proposed_message_ref. Keep customer bindings in SQL only. Store the immutable proposal before evaluation, append decisions to run_events and update campaign_bids.status from NULL. A campaign bundle lists accepted proposal hashes, blocked counts by code and ledger digest. No self-referential hashes.

Use RFC 8785 JSON bytes, UTF-8 and lowercase SHA-256 for artifact IDs. Handoff has exactly artifact_sha256 and short_reason (1–120 characters). Validate run, role, digest and trace membership on every fetch. Store remote lookup key separately. Never expose raw manifest, personal data, hydrated messages, source IDs or hidden truth via ops artifacts, traces visible to agents or prompts.

Analyst proposes rule and ruled_out from aggregates. The service binds source_run_id, allocates sequential L-01 through L-999 per scenario, reconstructs distinct supporting IDs privately, records SQL and evidence hashes, and adds status proposed with null promoted_ref. Store each evidence hash as a direct lesson_lineage parent. Require support_count equal to distinct ID count. Use FR-12, retaining decision actor and feedback details in run_events. On approval publish only the sanitized rule and index through the owner. Keep approved inactive until publication succeeds and next cycle starts. Recheck support, status, source_run_id and revocations on every read. Do not feed raw search hits into prompts.

Apply matching rules by ascending lesson_id. Conditions are conjunctive, critical means P1 or P2. Scope onboarding selects onboarding_agent, retention selects winback_agent, marketing and all cover all bidders. Suppress and set_hold veto a proposal for this cycle. Otherwise first switch_channel wins and boost_priority adds 0.25 once capped at 5000. Recompute cost. Log each applied ID. Revoke in one transaction including approved dependents, recording the event from FR-13. Forget removes the customer across seed stores, SQL support lists, caches and customer events, audits an opaque receipt, and demotes only if support falls below five. Exclude forgotten IDs on reseed using a private keyed tombstone. Invalidate affected reports. No remote erasure claim.

## 3. Deterministic Arbiter Specification

The Arbiter is a deterministic software algorithm. It evaluates competing bids against customer attention budgets, priority tiers, grounding verification, and net score.

### 3.1 Input State Specification
For each customer $c$ and dispatch opportunity, the Arbiter receives:
1. Customer State: `customer_id`, `owner_type` (`direct` or `partner`), `remaining_budget` ($B_{\text{remaining}}$).
2. Candidate Bids: Array of bids conforming to `bid_schema.json`.

### 3.2 Numbered Evaluation Rules
1. Route authenticated service and transactional templates outside marketing. Log service as BYPASS_SERVICE_EXEMPT and transactional as a separate TRANSACTIONAL_SENT trace. Neither consumes budget or a marketing slot. Reject unknown categories.
2. Expand only treatment cohorts. Reject injected holdout targets before any agent call.
3. **Grounding Gate Verification:** For each marketing bid:
   - For every claim in `bid.claims`: Verify `source_ref` exists, is active in `brand-playbooks-dp` or `active_lessons` or the current signed-off cohort snapshot, matches field and unit, and the typed comparison holds.
   - If any claim fails verification: Assign status `BLOCKED_UNGROUNDED` with templated reason: `"Blocked by Grounding Gate: claim {claim_id} on field {claim_field} failed verification against source {source_ref}."`
4. **Holdout Protection:** If customer is assigned to the sealed holdout partition: Assign status `BLOCKED_HOLDOUT` with templated reason: `"Blocked: customer is assigned to the sealed experimental holdout control partition."`
5. **Ownership Gating:** For every marketing bid targeting an account where `owner_type == 'partner'`: Assign status `BLOCKED_OWNERSHIP` with templated reason: `"Blocked by ownership policy: customer is partner-owned ({owner_id}). Direct corporate marketing prohibited."`
6. **Budget Sufficiency:** For every marketing bid where $\text{attention\_cost} > B_{\text{remaining}}$: Assign status `LOST_BUDGET_EXHAUSTED` with templated reason: `"Rejected: attention cost {attention_cost} exceeds remaining weekly budget {remaining_budget} (limit {weekly_limit})."`
7. **Net Score Computation:** For each remaining eligible marketing bid, compute:
   $$\text{Score}(bid) = \text{expected\_value} - \text{attention\_cost}$$
8. **Positive Score Gate:**
   - If $\text{Score} \le 0$: Assign status `LOST_SCORE_NOT_POSITIVE` with templated reason: `"Rejected: net score {score} <= 0 (expected value {expected_value} does not exceed attention cost {attention_cost})."`
   - If no eligible bid has $\text{Score} > 0$: Nothing is dispatched; write one trace row with reason `NO_POSITIVE_BID`.
9. **Tie-Breaking & Winner Selection:**
   - Filter to bids with $\text{Score} > 0$.
   - Sort eligible bids by:
     1. Primary: $\text{Score}$ descending.
     2. Secondary (tie-break): `expected_value` descending.
     3. Tertiary (tie-break): `bid_id` ascending lexical order.
   - Top-ranked bid is awarded `WON` with templated reason: `"Awarded: net score {score} (expected value {expected_value} - attention cost {attention_cost}) fits remaining budget {remaining_budget}."`
   - Competing bids are marked `LOST_TO_HIGHER_SCORE` with templated reason: `"Outranked by winning bid {winning_bid_id} by rank with score {winning_score} vs {score} (expected value {winning_value} vs {expected_value})."`
10. Plan WON provisionally. At dispatch serialize per customer with the same lock used by context updates. Recheck holdout, sources and budget, then guard. Deduct only on committed simulated dispatch. No runner-up retry. Remaining budget is 2 minus marketing costs in (now − 7 days, now] for this run and its ancestors only. Use dispatch_log joined to campaign_bids, never a weekly reset. Enforce one dispatch per run/customer. Trace NO_POSITIVE_BID only if no plan winner.

---

## 4. Pre-Send Guard & Hydrator Specification

### 4.1 Authoritative Pre-Send Guard Specification
Executed at T-0 ms immediately prior to dispatch on each winning bid:
1. **Parallel Queries:** Queries `support_tickets_sanitized` and `customers_sanitized` in parallel for the target `customer_id`.
2. **Per-Call Timeout:** Enforces strict `statement_timeout = '800ms'`.
3. **Evaluation Checks:**
   - **Open Support Friction:** If customer has an active ticket with `status == 'open'` and `severity IN ('P1', 'P2')`: Override winning bid to `BLOCKED_POLICY`. Templated reason: `"Dispatch blocked at T-0 ms: customer filed active P1/P2 support ticket {ticket_id}."`
   - **Marketing Opt-Out:** If `opted_in_marketing == FALSE`: Override winning bid to `BLOCKED_POLICY`. Templated reason: `"Dispatch blocked: customer opted out of marketing communications."`
   - **Partner Ownership Conflict:** If `owner_type == 'partner'`: Override winning bid to `BLOCKED_OWNERSHIP`.
4. **Fail-Closed Safety:** If operational lookup times out (>800ms) or database connection errors:
   - Override winning bid to `FAIL_CLOSED`.
   - Templated reason: `"Dispatch aborted at T-0 ms: pre-send operational lookup timed out (>800ms) or encountered database error. Fail-closed safety enforced."`
   - Fail-closed events are audited and reported separately from policy blocks.

### 4.2 Deterministic Non-LLM Hydrator Specification
1. **Whitelist Enforcement:** Fills ONLY whitelisted placeholders `{{first_name}}` and `{{company_name}}`.
2. Remove the two exact permitted tokens from a validation copy of each string. Reject any remaining brace. Substitute once without recursion.
3. **Execution at T-0 ms:** Retrieves contact fields from `customers_pii` using `hydrator_ro` role, performs deterministic string substitution, renders body and subject into `dispatch_log`, and generates `idempotency_key = sha256(canonical([run_id, customer_id, cycle, channel]))`.

---


Apply a single 800 ms wall deadline including lock and connection acquisition. Missing context or ambiguous reads fail closed. Check ownership before ticket severity before consent. On error roll back and record failure separately after recovery. Commit guard, dispatch and final decision atomically. Never contact a real channel.

## 5. Reproducible experiments

Rank by HMAC-SHA256 with HOLDOUT_HMAC_SECRET on canonical [experiment_id, seed, customer_id], ascending bytes then customer ID. Fix lowest 50 across cycles, variants and sweeps. Owner stores manifest only in raw, private SQL split_group mirrors membership. Generate C-001 through C-500. Use seeded independent uniform draws keyed by seed, customer, cycle and purpose (first 53 bits of SHA-256 of canonical tuple divided by 2^53, omit cycle for stable attributes). No arm in draw keys. Dispatch cycles four days apart. Fork Cycle 1 history for ON/OFF. OFF excludes all lessons, feedback and prior conversation context. Run baseline separately per ADR-27.

### 5.2 Mathematical Conversion & Fatigue Model
The simulator models recipient conversion for customer $i$ as:
$$p_i = \text{clip}\left(p0_i + \mathbb{I}[\text{bid matches sensitivity}_i] \cdot \text{delta\_claim} - \lambda_{\text{fatigue}} \cdot \max(0, \text{cadence}_i - \text{threshold}_i), 0, 1\right)$$
where probabilities are evaluated via Common Random Numbers (CRN) across arms within a seed.

### 5.3 Complete Published Parameter Specification Table

| Parameter | Nominal Value | Sweep Range | Tag | Purpose in Simulation |
| :--- | :---: | :---: | :---: | :--- |
| **Baseline Conversion ($p0$)** | Uniform(0.02, 0.12) | Low [0.01, 0.06], High [0.05, 0.20] | `[Assumption]` | Baseline conversion probability without campaign |
| **Claim True Uplift ($\text{delta\_claim}$)** | Uniform(-0.04, +0.06) | Low [-0.02, +0.03], High [-0.06, +0.10]| `[Assumption]` | True uplift from grounded, relevant message claims |
| **Fatigue Penalty ($\lambda_{\text{fatigue}}$)** | 0.025 per excess touch | {0.010, 0.025, 0.050} | `[Assumption]` | Linear penalty per touch exceeding threshold |
| **Cycle 1 Exploration Share** | 30% | {10%, 30%, 50%} | `[Assumption]` | Share of treatment customers receiving random valid claim variants |
| **Total Population ($N$)** | 500 accounts | Fixed Invariant | `[Fixed]` | Total customer population size |
| **Treatment Split** | 450 accounts | Fixed Invariant | `[Fixed]` | Accounts eligible for marketing bids and learning lift |
| **Holdout Split** | 50 accounts | Fixed Invariant | `[Fixed]` | Sealed HMAC-SHA256 holdout control accounts |
| **Simulation Seeds** | Seeds 101 to 120 (20 seeds) | Fixed Invariant | `[Fixed]` | Common Random Number seed range |
| **Bootstrap Resamples** | 1,000 resamples | Fixed Invariant | `[Fixed]` | Resamples for percentile bootstrap confidence intervals |

### 5.4 Sensitivity & Determinism Protocols
- **Sensitivity Protocol:** One parameter swept at a time across its range with all others at nominal. Generates `sensitivity_report.json`, recording whether the sign and CI conclusion of E1 changes.
- **Determinism** — Request temperature zero, record actual model version and parameters in Meko. Fresh inference may vary. Historical inspection reads verified Meko artifacts only.

---


Use the clipped additive model above. Draw tenure uniformly from 1–180 days. New means under 90 days. Assign upper half of baseline range to new accounts, lower half to established. Use badge vs email assignment probabilities 0.8 vs 0.2 for new and the reverse for established in exploration. Subtract 0.005 for badge within both bands before clipping. Show observed strata even if no reversal occurs. Draw threshold uniformly 1–4, sensitivity uniformly across sla, discount, feature and uplift once per claim field per seed. Use first matching claim only. Cadence in formula counts actual rolling marketing touches including current send. For no send use p0 alone. One outcome per customer per run, null bid_id when unsent. Conversion iff uniform draw below p. Other engagement flags default false and are outside P0 metrics.

Analyst compares dispatched badge vs email within tenure, standardizing to treatment tenure shares. Require both channels in each stratum with at least five observations each. Otherwise skip that comparison. Confidence is fraction of 1,000 within-stratum bootstrap estimates above zero. Present aggregate and adjusted differences to reviewer. Use actual recorded human decisions keyed to exact candidate evidence for replay. Missing review blocks governed evaluation. Use separate scripted fixtures only for tests. Demote harmful rules after measurement using paired ON/OFF differences on matched treatment accounts with a single applied rule, bootstrap customers within seed, require at least five pairs and negative 97.5th percentile. Defer overlapping effects.

Compute PRD metrics on Cycle 2. Use governed ON vs baseline ON for E3/E4. Evaluate dispatched claims independently against hidden truth. E4 uses mean counterfactual change in p with each rule enabled versus removed on matching accounts, holding other rules fixed. Undefined effects excluded with counts. Zero denominator yields N/A. Bootstrap paired seed estimates with Python Random(101), linear percentiles, report valid n and suppress incomplete 20-seed conclusions. No expected sign requirement.

## 6. Deployment checks

Require the [Meko runtime contract](MEKO.md). See [integration checks](ARCHITECTURE.md). All live checks require evidence from the target deployment.
