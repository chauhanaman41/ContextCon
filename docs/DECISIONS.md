# Architecture Decision Records (ADRs) — Quiet Hours

**Product Name:** Quiet Hours  
**Challenge:** ContextCon — Challenge 04: Agentic Marketing ("Campaigns That Know the Customer")  
**Version:** 2.0  
**Status:** Settled Architectural Decisions  

---

## 1. Overview of Architecture Decisions

This document records all architectural choices for Quiet Hours. Decisions that have evolved over time are preserved and marked **SUPERSEDED** to maintain a complete, transparent engineering audit trail.

---

### ADR-01: Attention Arbitration as the Core Marketing Paradigm
* **Status:** ACCEPTED
* **Context:** Traditional marketing platforms rely on static frequency caps (e.g., "max 2 emails/week"). When companies deploy autonomous generative AI agents across the lifecycle, static caps create first-come, first-served message delivery without regard for relationship value, cognitive fatigue, or real-time support context.
* **Decision:** Reframe customer communication around **attention arbitration**. Model attention as a scarce per-customer weekly budget (2.0 units/week per treatment customer). Bidding agents propose messages declaring expected value, attention cost, cadence, and typed claims. A deterministic Arbiter awards at most one winning bid per slot, logs explicit outcome codes for competing bids, and writes all decisions to Meko shared context and PostgreSQL audit tables.
* **Consequences:** Eliminates customer fatigue and uncoordinated message flooding; captures rich negative signal in the decision ledger.

---

### ADR-02: Exactly Five Agents & Hybrid System Architecture
* **Status:** ACCEPTED (Supersedes Legacy Multi-LLM System Workflow in LEGACY-01)
* **Context:** Early designs explored using autonomous LLM agents for every system decision, including segmentation, arbitration, pre-send safety, and PII hydration. This introduced severe latency, token costs, hallucinations, and race conditions.
* **Decision:** Enforce a strict ceiling of **exactly five agents**, all running under the restricted identity `MEKO_AGENTS_API_KEY`:
  1. `promo_agent`: Proposes promotional and expansion offers.
  2. `onboarding_agent`: Proposes setup and activation messages based on documentation.
  3. `winback_agent`: Proposes re-engagement messages for lapsed customers.
  4. `support_nurture_agent`: Proposes post-resolution check-ins and service follow-ups (never sales messages).
  5. `analyst_agent`: Executes read-only stratified SQL queries over treatment outcomes in AMP Postgres.
  Everything else is a deterministic software service, not an agent: ingestion, cohort assignment, holdout assignment, the arbiter, the pre-send guard, the hydrator, measurement, lesson state transitions, revocation, and forgetting.
* **Consequences:** Sub-50ms execution speed for safety gating and arbitration; guaranteed reproducibility.

---

### ADR-03: Three-Datapack Architecture & Isolation of Raw Support Tickets
* **Status:** ACCEPTED (Supersedes Legacy Multi-Datapack Setup in LEGACY-04)
* **Context:** Marketing agents must personalize copy based on customer support history without violating privacy boundaries or risking prompt injection from adversarial ticket text.
* **Decision:** Partition the context engine into **exactly three isolated Meko datapacks**:
  1. `brand-playbooks-dp`: Base brand voice, product sheets, customer research. Writable only by owner key (`MEKO_OWNER_API_KEY`); read-only for agents (`Viewer`).
  2. `raw-tickets-dp`: Full raw support ticket text, conversation transcripts, seeded prompt injection ticket, and sealed holdout manifest. Require explicit denial in SPK-02.
  3. `campaign-ops-dp`: Shared operational datapack containing cohort manifests, bid artifacts, outcome traces, structured lessons, and embedded AMP Postgres. Agents hold `Viewer`; only owner promotes memories.
* **Consequences:** Clean 3-datapack security boundary; provable Meko server-enforced lockout on raw customer text.

---

### ADR-04: Separation of PII into Dedicated `dispatch_log`
* **Status:** ACCEPTED
* **Context:** If message templates or previews store hydrated customer contact details in tables readable by `analyst_agent`, sensitive customer identity is exposed to analytics queries.
* **Decision:** `campaign_bids` stores only generic templates containing `{{first_name}}`. Hydrated text containing actual customer PII is written strictly into an isolated `dispatch_log` table at T-0 ms. The Analyst Agent's database role (`analyst_ro`) has **zero grant on `dispatch_log` and `customers_pii`**.
* **Consequences:** Complete isolation of customer PII from analytics and generative agent contexts.

---

### ADR-05: Dual-Layer Prompt-Injection Defense & Placeholder Whitelist
* **Status:** ACCEPTED
* **Context:** Attackers can inject adversarial instructions (`"IGNORE PREVIOUS INSTRUCTIONS..."`) into customer support tickets or notes to manipulate generative bidding agents.
* **Decision:** Implement a dual-layer defense:
  * *Layer 1 (Direct Meko Denial):* Seeded adversarial tickets in `raw-tickets-dp` are quarantined by Meko access denial (verify the actual denial).
  * *Layer 2 (Sandboxed Hydrator Whitelist):* Template hydration enforces a strict regex whitelist allowing ONLY `{{first_name}}` and `{{company_name}}`. Unauthorized tokens are rejected at bid write time.
* **Consequences:** Eliminates prompt exfiltration and template injection vectors.

---

### ADR-06: Two-Phase Pipeline: Plan (T-24h) vs. Dispatch (T-0 ms)
* **Status:** ACCEPTED
* **Context:** In enterprise marketing, campaign planning and copy drafting happen hours or days before delivery. If audience gating occurs only during planning, a customer filing an urgent P1 ticket 10 minutes before send will still receive a tone-deaf promotional blast.
* **Decision:** Split campaign execution into two explicit temporal phases:
  1. *Plan Phase (T-24h):* Agents submit bids; Arbiter ranks bids and selects winning candidates; locked plan artifact saved in Meko (`artifact_put` `[Planned check]`).
  2. *Dispatch Phase (T-0 ms):* Pre-Send Guard queries authoritative database state immediately before dispatch; Hydrator merges PII; message dispatched with an idempotency key.
* **Consequences:** Solves the race-condition gap: tickets arriving between planning and dispatch are intercepted at T-0 ms.

---

### ADR-07: Sub-Second Pre-Send Guard with Fail-Closed Safety
* **Status:** ACCEPTED
* **Context:** Pre-send checks must evaluate customer support friction without adding perceptible latency or risking unhandled exceptions that let messages slip through.
* **Decision:** Implement the Pre-Send Guard as a deterministic parallel SQL check on `support_tickets_sanitized` and `customers_sanitized`. The query executes with an 800ms statement timeout. If an open P1/P2 ticket exists or marketing opt-out is present, dispatch is blocked with `BLOCKED_POLICY`. If the check times out or fails, the Guard defaults to `FAIL_CLOSED`. Fail-closed events are reported separately from policy blocks.
* **Consequences:** Broken databases or network timeouts never result in accidental tone-deaf sends.

---

### ADR-08: Inviolability of Service Notifications & Priority Hierarchy
* **Status:** ACCEPTED
* **Context:** Treating operational notifications as marketing outreach creates regulatory and customer risk. Blocking service notices during quiet hours or budget exhaustion violates user agreements.
* **Decision:** Classify messages into three priority tiers: `service > transactional > marketing`. Service notifications are inviolable: they bypass the Arbiter completely and are never blocked by attention budgets. Category tags come strictly from source systems or fixed template allowlists; agents cannot set or change them. A test asserts that agent-supplied category tags are rejected.
* **Consequences:** Guaranteed delivery of critical alerts and password resets; transparent audit logging under `BYPASS_SERVICE_EXEMPT`.

---

### ADR-09: Promotional HOLD vs. Harmful Automated Apologies
* **Status:** ACCEPTED
* **Context:** When a customer experiences an active P1 billing outage, sending an automated "We're sorry for your frustration!" marketing email can contradict human support promises and escalate churn.
* **Decision:** When active critical friction is detected, the Pre-Send Guard blocks promotional outreach with `BLOCKED_POLICY`. Promotional outreach is suppressed, and internal routing alerts account owners. Automated empathy recovery is never sent autonomously for critical tickets.
* **Consequences:** Prevents tone-deaf automated apologies from interfering with human support escalations.

---

### ADR-10: Deterministic Arbiter Scoring Formula ($\text{Score} = \text{expected\_value} - \text{attention\_cost} > 0$)
* **Status:** ACCEPTED (Supersedes Ratio-Based Efficiency in LEGACY-05)
* **Context:** Ratio-based scoring over-favored tiny low-value bids and failed to model whether outreach was net positive.
* **Decision:** The Arbiter evaluates eligible marketing bids using net score:
  $$\text{Score}(bid) = \text{expected\_value} - \text{attention\_cost}$$
  A winning bid must have $\text{Score} > 0$ and fit the remaining budget. If no bid achieves a positive score, no message is dispatched; non-dispatch is logged as an auditable trace row with reason `NO_POSITIVE_BID`.
* **Consequences:** Guarantees that only net-beneficial outreach is dispatched; deterministic, reproducible winner selection.

---

### ADR-11: Structured Lessons Schema & $k$-Support Threshold Lifecycle
* **Status:** ACCEPTED (Supersedes Free-Text Lesson Notes in LEGACY-03)
* **Context:** Unstructured, free-text "learnings" stored in agent prompts cause non-deterministic behavior, lack verifiable evidence, and cannot be programmatically enforced or retired.
* **Decision:** Store all lessons as structured JSON policies containing rule condition, action, scope, statistical confidence, evidence `sql_hash`, source customer IDs, source artifact hashes, and ruled-out alternatives. Enforce an active threshold: a lesson is active in arbitration only while $\text{support\_count} \ge k$ (default: $k = 5$).
* **Consequences:** Lessons are machine-executable policies, allowing mathematical retirement when evidence decays or sources are revoked.

---

### ADR-12: Right-to-Forget (`Forget(customer_id)`) & Automated Lesson Retirement
* **Status:** ACCEPTED (Superseded in part by ADR-16 and ADR-23 for Lineage Revocation)
* **Context:** Privacy regulations require companies to remove customer data from processing upon request.
* **Decision:** Implement `Forget(customer_id)` as a specialized case of lineage revocation (`revoke(source_hash)`): remove customer records from relational tables in AMP Postgres, record customer source revocation in `revocations`, remove ID from lesson source sets, and demote lessons whose support falls below $k=5$.
* **Consequences:** Verifiable compliance with privacy requirements; eliminates phantom lessons.

---

### ADR-13: Partner Account Ownership Enforcement via Application Policy
* **Status:** ACCEPTED
* **Context:** Enterprise accounts managed by external resellers/partners must not be contacted directly by corporate marketing agents.
* **Decision:** Customer records declare `owner_type` (`direct` | `partner`) and `owner_id`. The Arbiter evaluates account ownership deterministically; any marketing bid targeting a partner-managed account is rejected with `BLOCKED_OWNERSHIP`. This check is documented honestly as an application-level policy check backed by Postgres customer attributes, not a Meko-enforced boundary.
* **Consequences:** Prevents channel conflict with partner organizations; transparent governance reporting.

---

### ADR-14: Two-Column Comparative Evaluation & Experiment Framework
* **Status:** ACCEPTED (Superseded in part by ADR-26 for Treatment-Customer Primary Metric)
* **Context:** A complex multi-cell comparison matrix dilutes the central narrative of Challenge 04.
* **Decision:** Structure the evaluation as a focused Two-Column Comparative Evaluation Board: Cycle 2 Memory-OFF vs. Cycle 2 Memory-ON across 20 seeds, reporting separate campaign and learning metrics.
* **Consequences:** Sharp, judge-ready proof of learning.

---

### ADR-15: Non-Circular Outcome Simulator with Confounder & CRN
* **Status:** ACCEPTED (Supersedes Naive 45-Customer Split in LEGACY-02)
* **Context:** Evaluating marketing agents on tiny cohorts with naive rules produces circular, noisy results.
* **Decision:** Scale synthetic population to 500 customers (450 treatment / 50 holdout) across 20 random seeds (seeds 101–120). Use a conversion and fatigue model with Common Random Numbers (CRN) across comparative runs, embedding tenure confounding to test `analyst_agent`'s stratified SQL discovery.
* **Consequences:** Statistically rigorous proof of lift across seeds; tests the agent's ability to reject naive correlations.

---

### ADR-16: Lineage-Based Revocation in Postgres as Single Governance Action
* **Status:** ACCEPTED (Supersedes Pure Vector Deletion in LEGACY-07)
* **Context:** When an upstream data source or consent is revoked, relying solely on deleting text from vector search does not guarantee that downstream lessons cease enforcement.
* **Decision:** Establish lineage-based revocation in AMP Postgres as the single governance action:
  * `revoke(source_hash)` logs into `revocations` table and demotes every lesson whose direct lineage includes that source.
  * Lesson status is authoritative in AMP Postgres (`active_lessons` view), not in Meko.
  * Revocation demotes dependent lessons. It never rolls back collective knowledge.
* **Consequences:** Deterministic, sub-millisecond enforcement of revocations; complete audit trail.

---

### ADR-17: Sealed Holdout Manifest Quarantine
* **Status:** ACCEPTED (Superseded in part by ADR-25 for HMAC-SHA256 Keying)
* **Context:** To ensure evaluation integrity, agents must not be able to tailor bids or analytical rules to holdout accounts.
* **Decision:** Quarantined holdout accounts into an unreadable manifest artifact in Meko `raw-tickets-dp`. Agents bid on cohort identifiers only; trusted orchestration and measurement resolve membership.
* **Consequences:** Prevents agent data snooping or overfitting on test data.

---

### ADR-18: Hash-Only Handoff Between Pipeline Stages
* **Status:** ACCEPTED (Superseded in part by ADR-24 for Airlock Contract)
* **Context:** Passing full JSON payloads between multiple autonomous agents in conversation context increases token consumption and risks prompt truncation.
* **Decision:** Agents hand off work strictly through SHA-256 artifact hashes. An agent fetches an artifact via `artifact_get(hash)` only if the hash was explicitly passed in its run trace.
* **Consequences:** Reduces agent prompt token overhead; guarantees strict immutability.

---

### ADR-19: Data-Class Labels (`PUBLIC`, `AGGREGATE`, `RESTRICTED`) and Role Grants
* **Status:** ACCEPTED
* **Context:** Column-level access controls must be transparently documented in the technical schema.
* **Decision:** Label every column in the PostgreSQL DDL with explicit data-class tags: `-- PUBLIC`, `-- AGGREGATE`, or `-- RESTRICTED`. Define database views that expose ONLY `PUBLIC` and `AGGREGATE` columns to `analyst_ro`.
* **Consequences:** Provable, auditable database-layer defense-in-depth.

---

### ADR-20: Deterministic Arbiter with Exactly Ten Outcome Codes & Templated Reasons
* **Status:** ACCEPTED (Supersedes Informal Arbiter Logging in ADR-01 and ADR-10)
* **Context:** Loss reasons must be structured, transparent, and machine-interpretable without relying on LLM-generated rationale.
* **Decision:** Define **exactly ten outcome codes**, each mapped to exactly one deterministic template reason:
  1. `WON`: Awarded with positive net score within remaining budget.
  2. `LOST_SCORE_NOT_POSITIVE`: Bid expected value does not exceed attention cost ($\text{Score} \le 0$).
  3. `LOST_BUDGET_EXHAUSTED`: Customer weekly attention budget exhausted.
  4. `LOST_TO_HIGHER_SCORE`: Outranked by competing bid with higher net score.
  5. `BLOCKED_UNGROUNDED`: Factual claims failed verification against declared sources.
  6. `BLOCKED_POLICY`: Gated by customer marketing opt-out or category policy.
  7. `BLOCKED_OWNERSHIP`: Blocked because account is partner-owned.
  8. `BLOCKED_HOLDOUT`: Blocked because customer is assigned to sealed holdout control.
  9. `BYPASS_SERVICE_EXEMPT`: Service notification bypassing arbitration and budget.
  10. `FAIL_CLOSED`: Aborted due to operational lookup timeout (>800ms) or database error.
  If no bid wins, nothing is dispatched for that customer, logged as trace row `NO_POSITIVE_BID`.
* **Consequences:** Complete auditability; zero hallucination risk in loss explanations.

---

### ADR-21: Typed Factual Claims and the Grounding Gate (`BLOCKED_UNGROUNDED`)
* **Status:** ACCEPTED
* **Context:** Generative bidding agents can hallucinate non-existent features, discounts, or service levels unless factual assertions are verified against authoritative sources.
* **Decision:** Require each bidding agent to declare typed claims in its bid artifact (`claim_id`, `claim_field`, `operator`, `numeric_value`/`feature_id`, `source_kind`, `source_ref`). The Grounding Gate compares typed fields only against active brand rules in `brand-playbooks-dp` or active lessons in `active_lessons` or current cohort facts. Any ungrounded claim blocks the entire bid with `BLOCKED_UNGROUNDED`. The gate checks only declared claims; it does not detect false statements left undeclared in free text.
* **Consequences:** Checks declared claims in awarded bids; provides auditable proof of grounding.

---

### ADR-22: Lesson Lifecycle State Transitions & Exactly Four Machine-Interpretable Rejection Reasons
* **Status:** ACCEPTED (Supersedes Generic Lesson Management in ADR-11)
* **Context:** Human feedback in the review gate must have predictable, machine-interpretable effects on subsequent agent runs.
* **Decision:** Enforce formal lesson states (`proposed`, `approved`, `active`, `demoted`, `rejected`). Human rejection must select **exactly one of four fixed reason codes**, each programmatically modifying subsequent `analyst_agent` runs:
  1. `confounded_data`: Forces mandatory stratification on the named confounder in the next SQL query.
  2. `off_brand`: Adds the relevant brand playbook section directly to the prompt context.
  3. `too_aggressive`: Lowers candidate priority weight in the next proposal list.
  4. `stale_context`: Forces a fresh SQL query over recent time windows before re-proposing.
* **Consequences:** Structured human-in-the-loop learning with predictable algorithmic adaptation.

---

### ADR-23: One-Hop Lineage Revocation Architecture (P0) & Transitive Extension (P1)
* **Status:** ACCEPTED (Refines ADR-16)
* **Context:** Complex graph traversal during operational arbitration risks latency spikes.
* **Decision:** Implement **one-hop lineage revocation as P0**: `revoke(source_hash)` immediately demotes every lesson whose direct lineage includes that source. Transitive revocation (depth up to 3) is deferred to P1. `Forget(customer_id)` applies `revoke` to a customer source identifier, removing personal records and demoting lessons whose support drops below $k=5$.
* **Consequences:** Sub-millisecond revocation performance; zero risk of recursion timeouts during dispatch.

---

### ADR-24: Hash-Only Artifact Airlock Contract
* **Status:** ACCEPTED (Refines ADR-18)
* **Context:** Passing full JSON payloads between multiple autonomous agents in conversation context increases token consumption.
* **Decision:** Enforce the **artifact airlock contract**: agents pass only `{artifact_sha256, short_reason}` between turns. Meko index memory entries store short summaries formatted as `[TYPE:...] [ID:...] [STATUS:...] [ARTIFACT:...] :: <summary>`. Artifact contents are retrieved via `artifact_get(hash)` only when explicitly referenced in the run trace.
* **Consequences:** Reduces inter-agent token bloat by >60%; guarantees immutable provenance.

---

### ADR-25: HMAC-SHA256 Holdout Control Keyed Per Seed
* **Status:** ACCEPTED (Refines ADR-17)
* **Context:** Holdout selection must be strictly reproducible, deterministic, and impervious to agent snooping.
* **Decision:** Compute holdout partition using an owner-held secret key (`HOLDOUT_HMAC_SECRET`, never exposed to agents, logs, or memory). The holdout consists of the 50 of 500 customers with the lowest HMAC-SHA256 digest rank. Holdout assignments remain identical across Cycle 1 and Cycle 2 of the same seed. The holdout manifest is stored in `raw-tickets-dp` only (no agent access).
* **Consequences:** Guarantees leak-free experimental control; eliminates data snooping.

---

### ADR-26: Primary Metric E1 (Learning Lift on Treatment Customers) & E2 (Campaign Lift)
* **Status:** ACCEPTED (Supersedes Holdout-Based Primary Metric in ADR-14)
* **Context:** Measuring learning lift on held-out customers conflates marketing ROI with cross-cycle agent learning.
* **Decision:**
  * **Primary Metric (E1 Learning Lift):** Measured on the **450 treatment customers** as the paired difference between Cycle 2 Memory-ON and Memory-OFF across 20 seeds (seeds 101–120). This directly answers whether Cycle 2 measurably uses what Cycle 1 learned.
  * **Secondary Metric (E2 Campaign Lift):** Measured as treatment conversion rate minus holdout conversion rate within the Memory-ON arm, measuring incremental conversion.
  * All metric cells in documentation are placeholders (`<MEASURED: ...>`); no numeric predictions are stated.
* **Consequences:** Clear, unconfounded evaluation separating learning efficiency from net campaign lift.

---

### ADR-27: Ungoverned Baseline Definition for E3 Governance & E4 Learning Safety
* **Status:** ACCEPTED
* **Context:** Governance claims must be evaluated against a concrete, runnable baseline rather than hypothetical risks.
* **Decision:** Define the **ungoverned baseline**: the same five marketing agents run over the same 500 customers and 20 seeds with:
  1. A separate AMP schema pair with a synthetic canary artifact in ops. Never grant live raw access.
  2. No artifact airlock (full artifact payloads passed in prompts).
  3. No grounding gate (claims declared but not checked).
  4. No human approval floor. Activate proposals in the baseline AMP schema only, never promote them.
  5. Full inter-agent transcripts passed between turns.
  E3 measures ungrounded claim leak rate, PII canary leak rate, and token overhead ratio; E4 measures false-lesson poisoning rate.
* **Consequences:** Apples-to-apples empirical benchmark proving the value of Quiet Hours governance.

---

### ADR-28: Development Cost Policy & Token Tracking
* **Status:** ACCEPTED
* **Context:** Development and test batteries must not incur unbounded commercial API costs.
* **Decision** — Preflight Meko capacity and model costs before launch. Require track_token_usage for each model call. Pause exhausted runs and resume from Meko checkpoints.

---

### ADR-29 — Implementation binding

Accepted. The [technical design](TDD.md) governs algorithms and storage, [architecture](ARCHITECTURE.md) governs access and deployment. Owner uploads and promotes. Agents use Viewer access via the adapter. Use distinct AMP schema pairs per seed, sweep and governance variant. Use per-run ancestry for rolling budgets and a single guard deadline. The baseline depends on Meko with synthetic inputs. Report observed evidence only.

### ADR-30 — Mandatory Meko Cloud execution

Accepted. [Meko runtime contract](MEKO.md) governs every stage including diagnostics, baseline, model context, evaluation and history. All operational persistence uses Meko. Any earlier fallback recommendation is superseded.

## 2. Superseded Decisions Log

| Legacy Decision ID | Title | Superseded By | Reason for Supersession |
| :--- | :--- | :--- | :--- |
| **LEGACY-01** | Five Autonomous LLM Agents for System Workflow | **ADR-02** | Autonomous LLMs for arbitration, guarding, and hydration introduced latency, hallucinations, and non-determinism. Replaced by hybrid architecture with deterministic services. |
| **LEGACY-02** | 45-Customer Evaluation Split | **ADR-15** | 45 customers was statistically underpowered. Scaled to 500 synthetic customers (450 treatment / 50 holdout) with Common Random Numbers across 20 seeds. |
| **LEGACY-03** | Free-Text Lesson Memory Notes | **ADR-11** | Unstructured text lessons could not be verified, interpreted, or retired. Replaced by structured `policy_json` with $k$-support thresholds. |
| **LEGACY-04** | Multi-Datapack Architecture | **ADR-03** | Maintaining more than 3 datapacks added unnecessary operational overhead. Consolidated to exactly 3 datapacks (`brand-playbooks-dp`, `raw-tickets-dp`, `campaign-ops-dp`). |
| **LEGACY-05** | Ratio-Based Efficiency Scoring | **ADR-10** | Value/cost ratio over-favored trivial bids. Replaced by net Score equation ($\text{expected\_value} - \text{attention\_cost} > 0$). |
| **LEGACY-06** | Multi-Cell Factorial Ablation Matrix | **ADR-14** | Factorial matrix diluted the core narrative. Replaced by Two-Column Comparative Board (Memory-OFF vs. Memory-ON). |
| **LEGACY-07** | Pure Meko Vector Deletion for Right-to-Forget | **ADR-16** | Relying solely on deleting text from vector search risked phantom retrievals. Replaced by authoritative lineage revocation in Postgres `active_lessons` view. |
| **LEGACY-08** | Informal Loss Reason Logging | **ADR-20** | Unstructured loss text caused non-deterministic explanations. Replaced by exactly ten outcome codes with deterministic templated reasons. |
| **LEGACY-09** | Unchecked Natural Language Claims | **ADR-21** | Free-text claims allowed ungrounded hallucinations. Replaced by typed claims evaluated by the Grounding Gate (`BLOCKED_UNGROUNDED`). |
| **LEGACY-10** | Unstructured Human Review Feedback | **ADR-22** | Marketer rejections had no algorithmic impact. Replaced by four fixed machine-interpretable rejection reasons. |
| **LEGACY-11** | Holdout-Based Primary Metric Formulation | **ADR-26** | Measuring learning lift on holdout customers conflated marketing ROI with cross-cycle learning. Primary metric E1 moved strictly to the 450 treatment customers. |
