# Product Requirements Document (PRD) — Quiet Hours

**Product Name:** Quiet Hours  
**Tagline:** *"Attention arbitration for agentic marketing teams."*  
**Challenge:** ContextCon — Challenge 04: Agentic Marketing ("Campaigns That Know the Customer")  
**Version:** 2.0  
**Status:** Settled Technical Architecture  

---

## 1. Executive Summary & Objectives

### 1.1 The Multi-Agent Coordination Problem
Enterprise marketing teams deploy autonomous AI agents across research, customer segmentation, copywriting, channel planning, and lifecycle stages. When multiple agents independently target the same customer, they operate in silos:
- A promotional agent identifies an expansion-ready account and schedules an upsell pitch.
- An onboarding agent detects incomplete setup milestones and queues an activation guide.
- A win-back agent observes declining login frequency and triggers a discount offer.
- A support-nurture agent prepares a survey following a recently closed inquiry.

When multiple agents independently target the same customer, they operate without unified context. Customers suffer from attention exhaustion, conflicting messaging, and tone-deaf outreach — such as receiving a cheerful upgrade promotion while experiencing an active P1 billing dispute.

Traditional marketing automation platforms attempt to resolve this via static frequency caps (e.g., "maximum 2 emails per week"). These static rules are fundamentally flawed:
1. They operate on a first-come, first-served basis rather than maximizing expected relationship value.
2. They treat urgent operational notices identically to promotional blasts.
3. They ignore real-time customer support friction and partner-ownership boundaries.
4. They fail to carry empirical outcomes across campaigns, repeating the same mistakes month after month.

Recent empirical research on multi-agent system failures (Cemri et al., "Why Do Multi-Agent LLM Systems Fail?", arXiv:2503.13657, NeurIPS 2025) demonstrates that uncoordinated multi-agent teams frequently suffer from coordination breakdowns, compounding errors, and conflicting actions without shared context and authoritative arbitration.

### 1.2 Product Objectives
Existing frequency caps are static rules. Quiet Hours treats customer attention as a scarce weekly budget that agents bid for. The deterministic arbiter uses full customer context (support state, recent outcomes, ownership rules) and verifies typed factual claims against active brand rules. Every decision and loss reason is written into the private decision ledger, so Cycle 2 starts with approved lessons, and performance differences are measured on treatment customers across 20 seeds [Simulated].

---

## 2. Scope & Priority Cut Line

### 2.1 P0 (Never Cut — Core Build)
- Cohort and holdout assignment (deterministic HMAC-SHA256 split).
- Exactly five marketing agents (`promo_agent`, `onboarding_agent`, `winback_agent`, `support_nurture_agent`, `analyst_agent`) on `MEKO_AGENTS_API_KEY`.
- Bidding agents authoring subject, body, channel, cadence, and typed claims inside a bid artifact.
- Deterministic Arbiter with weekly attention budget and 10 explicit outcome codes with templated reasons.
- Pre-Send Guard (deterministic, fail-closed at T-0 ms).
- Non-LLM hydrator with placeholder whitelist (`{{first_name}}`, `{{company_name}}`).
- Service message bypass (`BYPASS_SERVICE_EXEMPT`) with source allowlist.
- Typed claims and Grounding Gate (`BLOCKED_UNGROUNDED`).
- Structured lesson lifecycle with Human Gate and 4 machine-interpretable rejection reasons.
- One-hop lineage-based revocation (`revoke(source_hash)`) and right-to-forget (`Forget(customer_id)`).
- Two-cycle experiment setup with E1 (primary learning lift on treatment customers) and E2 (campaign net lift).
- E3 (governance) and E4 (learning safety) evaluated against the ungoverned baseline.
- 20-seed percentile bootstrap statistical evaluation (seeds 101–120).
- Decision ledger and demo control room screens.

### 2.2 P1 (Cut First if Constrained)
- Transitive lineage revocation (depth up to 3).
- Pre-flight knowledge gap check using Meko self-learning shortfall detection tools `[Planned check]`.
- Interactive UI sensitivity view (publish Meko artifact `sensitivity_report.json`).
- Cost per conversion tracking (P1 metric).
- Per-seed confidence interval summary appendix.

### 2.3 Production Path, Not Built
Production path, not built: multi-client isolation, live Sales and Support channels, cross-harness agents.

### 2.4 Cut Entirely (Excluded Concepts)
The following concepts are not part of the active product design and are documented solely in [docs/REVIEW_HISTORY.md](REVIEW_HISTORY.md) as considered and cut:
Auction models, hindsight regret, calibration audits, Brier scores, silence scoring, customer-side agents, exclusivity leases, circuit breakers, YAML packs, Git/PR framing, database branching, persona modes, chat-first interface, public-health notifications, factorial boards, speculative dynamic-model concepts, market simulation, predictive treatment estimators, contradiction linters, cross-department baton passes, and cross-model reviews. All historical details reside strictly in REVIEW_HISTORY.md.

---

## 3. Functional Requirements (FR)

Every stage requires the [Meko Cloud runtime](MEKO.md), including evaluation and read-only replay. No campaign may progress on substitute infrastructure.

### FR-01: Exactly Five Agents
Quiet Hours deploys **exactly five marketing agents**, all running under the restricted Meko identity `MEKO_AGENTS_API_KEY`:
1. `promo_agent`: Proposes promotional and expansion offers.
2. `onboarding_agent`: Proposes setup and activation messages based on knowledge base documentation.
3. `winback_agent`: Proposes re-engagement messages to lapsed customers.
4. `support_nurture_agent`: Proposes post-resolution check-ins and service follow-ups (never sales pitches).
5. `analyst_agent`: Runs read-only stratified SQL queries over treatment outcomes in AMP Postgres and proposes structured lessons.
Each bidding agent writes its own subject, body, channel, cadence, and typed claims inside a bid artifact. Everything else is a deterministic software service, not an agent: ingestion, cohort assignment, holdout assignment, the arbiter, the pre-send guard, the hydrator, measurement, lesson state transitions, revocation, and forgetting.

### FR-02: Identity Separation & Least-Privilege Grants
1. `MEKO_OWNER_API_KEY`: Owner identity. Used by scripted ingestion, the holdout splitter, the measurement service, and the human approval gate. Only this identity can promote memory and write `brand-playbooks-dp`.
2. `MEKO_AGENTS_API_KEY`: Restricted identity. Used by the five agents only. Granted `Viewer` on `brand-playbooks-dp` and `Viewer` on `campaign-ops-dp`. Never granted access to `raw-tickets-dp` (require explicit denial in SPK-02).
3. Postgres Roles: Dedicated database roles defined in DDL: `app_rw` (arbitration and approval gate), `guard_ro`, `analyst_ro` (sanitized views only), `hydrator_ro` (contact fields for final dispatch only), and `measurement_ro`.

### FR-03: Three Datapacks
Quiet Hours provisions **exactly three Meko datapacks**:
1. `brand-playbooks-dp`: Brand guidelines, tone, product sheets, customer research (knowledge base). Read-only for agents (`Viewer`). Writable only by owner key.
2. `raw-tickets-dp`: Raw customer and support ticket text, the seeded prompt injection ticket, and the sealed holdout manifest. Quarantined from all agents (no agent grant).
3. `campaign-ops-dp`: Cohort manifests, bid artifacts, structured lessons, campaign bundles, decision ledger, and embedded AMP Postgres. Agents hold `Viewer`; only the owner key promotes memories.

### FR-04: Deterministic Cohort Assignment
Cohorts are assigned by deterministic code from enum fields (plan tier, tenure band, last-ticket category, open-ticket severity). The `cohort_manifest` contains no customer IDs, names, or emails. Bidders receive cohort-level customer context only.

### FR-05: Weekly Attention Budget
Each treatment customer receives an attention budget of 2.0 units per week for marketing messages:
- Channel attention cost: `email` = 1.0 unit, `in_app_badge` = 0.5 units, `sms_push` = 2.0 units.
- A bid's score = $\text{expected\_value} - \text{attention\_cost}$. The $\text{expected\_value}$ is declared in the bid's typed fields in the same units.
- A bid can win only if its score is greater than 0 ($\text{Score} > 0$) and its attention cost fits the remaining budget ($B_{\text{remaining}} \ge \text{attention\_cost}$).

### FR-06: Deterministic Arbiter & Outcome Codes
Each cycle, the Arbiter picks at most one winning bid per customer:
- Ties are broken by higher `expected_value`, then by lower `bid_id`.
- Every losing or blocked bid is written to the decision ledger with an outcome code and a templated reason generated from its own fields. No LLM writes reasons.
- Outcome codes (exactly these 10):
  1. `WON`: Selected with positive net score within remaining attention budget.
  2. `LOST_SCORE_NOT_POSITIVE`: Bid expected value does not exceed attention cost ($\text{Score} \le 0$).
  3. `LOST_BUDGET_EXHAUSTED`: Customer weekly attention budget exhausted.
  4. `LOST_TO_HIGHER_SCORE`: Outranked by competing bid with higher rank including tie-breaks.
  5. `BLOCKED_UNGROUNDED`: Factual claims failed verification against declared sources.
  6. `BLOCKED_POLICY`: Gated by customer marketing opt-out or category policy.
  7. `BLOCKED_OWNERSHIP`: Blocked because account is partner-owned.
  8. `BLOCKED_HOLDOUT`: Blocked because customer is assigned to the sealed holdout control.
  9. `BYPASS_SERVICE_EXEMPT`: Service notification bypassing arbitration and attention budget.
  10. `FAIL_CLOSED`: Aborted due to operational lookup timeout (>800ms) or database error.
- If no bid wins, nothing is dispatched for that customer. Recorded as one trace row with reason `NO_POSITIVE_BID`. It is not a feature.

### FR-07: Inviolable Service Messages
Password resets, billing receipts, and replies to an open support ticket are service messages:
- Bypass the arbiter and attention budget; logged as `BYPASS_SERVICE_EXEMPT`.
- Category tag comes strictly from the source system or a fixed template allowlist. No agent can set or change it.
- A test asserts that an agent-supplied category tag is rejected.

### FR-08: Pre-Send Guard (Fail-Closed at T-0 ms)
Runs immediately before dispatch on each winning bid:
- Checks: open P1 or P2 ticket for the customer, opt-out status, and ownership.
- If the guard cannot read its inputs within the timeout, the bid is blocked with `FAIL_CLOSED`.
- Checks run in parallel under one 800 ms deadline.
- Fail-closed events are reported separately from policy blocks.

### FR-09: Application Ownership Policy
Each customer has `owner_type` (`direct` | `partner`). Marketing bids to partner-owned customers are blocked with `BLOCKED_OWNERSHIP`. This is an application-level policy check, not a Meko-enforced boundary, and the documentation states this explicitly.

### FR-10: Deterministic Hydrator
Fills only whitelisted placeholders: `{{first_name}}` and `{{company_name}}`. Any other placeholder is rejected at write time. The hydrator runs only at dispatch, and only the runtime reader `hydrator_ro` can read contact fields.

### FR-11: Typed Claims & Grounding Gate (`BLOCKED_UNGROUNDED`)
1. Each claim declared in a bid is strictly typed: `claim_id`; `claim_field` (must exist in brand rule registry); `operator` (`<=`, `>=`, `==`); `numeric_value` and `unit` for numeric claims, or `feature_id` for feature claims; `source_kind` (`brand_rule` | `active_lesson` | `cohort_artifact`); `source_ref`.
2. The gate compares typed fields only. It never parses natural language.
3. A claim is grounded only if `source_ref` exists, is in an active state, and the typed comparison holds against the source.
4. Any ungrounded claim blocks the whole bid with `BLOCKED_UNGROUNDED` and a templated reason naming the `claim_id` and failing field.
5. *Explicit Limit:* The gate checks only claims declared in the bid. It does not detect false statements left undeclared in free text.

### FR-12: Structured Lessons & Human Gate
1. Fields: `lesson_id`; `rule` (typed); `status`; `support_count`; `k_threshold` (fixed 5); `source_customer_ids`; `source_artifact_hashes`; `ruled_out` (the alternative the lesson rejected); `created_by_agent`; `promoted_ref`; `created_at`.
2. Lifecycle states: `proposed`, `approved`, `active`, `demoted`, `rejected`.
3. State transitions:
   - `proposed` → `approved`: Human approves, and $\text{support\_count} \ge 5$.
   - `proposed` → `rejected`: Human rejects with exactly one reason code from: `confounded_data`, `off_brand`, `too_aggressive`, `stale_context`.
   - `approved` → `active`: Activated at the start of the next cycle.
   - `active` → `demoted`: A source is revoked, or the next cycle's measured lift has a CI upper bound below 0.
4. Rejection effects (each changes the next Analyst run):
   - `confounded_data`: Analyst must stratify by the named confounder in its next query.
   - `off_brand`: The named brand rule is added to the Analyst's prompt context.
   - `too_aggressive`: The candidate's priority is lowered in the next proposal list.
   - `stale_context`: Analyst must re-run its query on data newer than candidate's source window before re-proposing.
5. Discovery reads treatment outcomes only. It never reads holdout data.
6. Demotion is decided by the measurement service after a cycle is measured and applies from the following cycle.
7. Promoted knowledge can include pending or stale entries. Filter all retrieval through active_lessons. The full lifecycle lives in Postgres.

### FR-13: Lineage-Based Revocation & Right-to-Forget
1. Lineage table: `lesson_id`, `parent_ref`, `parent_kind` (`brand_rule` | `cohort_artifact` | `raw_batch` | `active_lesson`), recorded at creation.
2. P0 Scope: One-hop revocation. `revoke(source_hash)` demotes every lesson whose direct lineage includes that source. Transitive revocation (depth up to 3) is P1.
3. `revoke` writes a `revocations` row (`source_hash`, `reason`, `actor`, `revoked_at`) and a trace event `LESSON_DEMOTED_BY_REVOCATION` with `lesson_id`, `root_revoked_ref`, and effect.
4. `Forget(customer_id)` is `revoke` applied to the customer as a source: personal records are deleted from Postgres, the customer ID is removed from lesson source sets, lessons whose support count drops below $k$ ($k=5$) are demoted, and the removal is traced.
5. Revocation demotes dependent lessons. It never rolls back collective knowledge.
6. *Wording Rule:* Use "removed from agent retrieval" or "demoted by revocation." Never claim physical erasure. Lesson state is authoritative in Postgres. Meko may still return a demoted entry in search, and the filter is enforced in code.
7. *Honest Limit:* Revocation covers only what the system generated from tracked sources. It does not remove anything a language model absorbed during training.

### FR-14: Hash-Only Handoff & Artifact Airlock
1. Canonical JSON artifacts, addressed by SHA-256. Agents pass only `{artifact_sha256, short_reason}` between turns.
2. An agent may fetch an artifact only if its hash appears in the run trace.
3. Artifact contracts: `cohort_manifest`; `holdout_manifest` (`raw-tickets-dp` only); `bid_artifact` (with claims, linked separately to ledger outcomes); `campaign_bundle` (accepted bids, blocked-bid summary, decision ledger hash).
4. Meko stores short index entries in `campaign-ops-dp` with this template:  
   `[TYPE:<cohort_index|lesson_index|rule_override|bundle_index>] [ID:<entity_id>] [STATUS:<active|demoted>] [ARTIFACT:<sha256_or_none>] :: <one-sentence summary>`
5. SPK-04 verifies artifact isolation. Missing isolation blocks readiness. AMP holds references and access rules. Artifact bytes must come from Meko.

### FR-15: Sealed Holdout Control
1. Per experiment ID and seed, an owner-held secret key (`HOLDOUT_HMAC_SECRET`, never exposed to agents, logs, or memory) computes HMAC-SHA256 of canonical `[experiment_id, seed, customer_id]`. The holdout is the 50 of 500 customers with the lowest digest rank.
2. The holdout is identical across Cycle 1 and Cycle 2 of the same experiment and seed.
3. The arbiter checks at dispatch that no bid targets a holdout customer. A failed check blocks the bid with `BLOCKED_HOLDOUT`.
4. No agent receives the key, the holdout manifest, or holdout outcomes.
5. Holdout manifest lives in `raw-tickets-dp` only.

---

## 4. Experimental Framework & Metric Specifications

### 4.1 Four Core Experiments
Evaluations are run across 20 seeds (seeds 101–120), with 500 customers (450 treatment, 50 holdout) [Simulated]:
* **E1: Learning Lift (Primary):** Cycle 2 Memory-ON minus Memory-OFF paired difference on the 450 treatment customers per seed. Answers whether Cycle 2 measurably uses what Cycle 1 learned.
* **E2: Campaign Lift:** Treatment conversion rate minus holdout conversion rate within the Memory-ON arm. Measures conversion differences. Reported separately from E1.
* **E3: Governance:** Governed system versus ungoverned baseline on ungrounded claim leak rate, PII canary leak rate, and inter-agent token overhead.
* **E4: Learning Safety:** False-lesson poisoning rate in Cycle 2, comparing governed human gate against ungoverned baseline.

### 4.2 Metric Definitions & Placeholder Register
All metric values in this specification are placeholders; no numeric predictions are made:

| Metric Name | Experiment | Formal Numerator / Denominator | Governed Metric [Simulated] | Baseline Reference [Simulated] |
| :--- | :--- | :--- | :---: | :---: |
| **Treatment Learning Lift** | E1 (Primary) | Paired difference $\text{Conv}_{\text{Mem-ON}} - \text{Conv}_{\text{Mem-OFF}}$ on 450 treatment customers | `<MEASURED: E1_LEARNING_LIFT>` | `<MEASURED: E1_BASELINE_REF>` |
| **Campaign Net Lift** | E2 | Net lift $\text{Conv}_{\text{treatment}} - \text{Conv}_{\text{holdout}}$ within Memory-ON arm | `<MEASURED: E2_CAMPAIGN_LIFT>` | `<MEASURED: E2_HOLDOUT_REF>` |
| **Ungrounded Claim Leak Rate**| E3 | Dispatched marketing bids with an ungrounded claim / dispatched marketing bids in each arm | `<MEASURED: E3_CLAIM_LEAK>` | `<MEASURED: E3_UNGOVERNED_LEAK>` |
| **PII Canary Leak Rate** | E3 | Dispatched bids containing canary email string / total generated bids | `<MEASURED: E3_PII_LEAK>` | `<MEASURED: E3_UNGOVERNED_PII>` |
| **Token Overhead Ratio** | E3 | Total prompt tokens (governed) / total prompt tokens (baseline) | `<MEASURED: E3_TOKEN_RATIO>` | `<MEASURED: E3_BASELINE_TOKENS>` |
| **Poisoning Rate** | E4 | Active Cycle 2 lessons with true uplift $\le 0$ / active Cycle 2 lessons (or N/A) | `<MEASURED: E4_POISONING_RATE>` | `<MEASURED: E4_UNGOVERNED_POISON>` |
| **Cost per Conversion (P1)** | Secondary | Total LLM and Meko API call cost / total treatment customer conversions | `<MEASURED: COST_PER_CONVERSION>` | `<MEASURED: BASELINE_COST>` |

### 4.3 Statistical Estimation Method
- Primary confidence interval: Percentile bootstrap with 1,000 resamples over the 20 seed-level estimates.
- Report the mean, the 95% CI, and the count of positive seed differences.
- Per-seed CIs appear only in an appendix. No other interval method is used.

---

## 5. Honest Product Limits

1. **Declared-Claims-Only Grounding:** The grounding gate validates only claims declared in the bid's typed fields. It does not detect false statements left undeclared in free-text prose.
2. **Training-Data Boundary:** Revocation removes operational lessons derived from tracked sources. It cannot remove knowledge absorbed by a language model during pre-training.
3. **Retrieval-Time Enforcement:** Lesson state is authoritative in AMP Postgres (`active_lessons` view). Meko vector search may return demoted entries; exclusion is strictly enforced in application code.
4. **Simulated Metrics:** All metrics, conversion rates, and lift estimates are simulated and explicitly labelled `[Simulated]`.

---

## 6. Demo

Follow the [seven-beat storyboard](DEMO.md).
