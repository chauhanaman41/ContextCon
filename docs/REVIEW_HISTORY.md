# Review History & Gap Resolutions — Quiet Hours

> Historical design discussion only. Past-tense statements and verification claims are not evidence. See [current decisions](DECISIONS.md) and [deployment checks](ARCHITECTURE.md).

**Product Name:** Quiet Hours  
**Challenge:** ContextCon — Challenge 04: Agentic Marketing ("Campaigns That Know the Customer")  
**Purpose:** Historical engineering archive consolidating all architectural reviews, persona critiques, open questions, gap analyses, buyer evaluations, and considered-then-cut concepts.  
**Notice:** *This document is the sole designated repository location where legacy review identifiers (`OQ-*`, `GAP-*`, `B*`, `H*`, `M*`, `BUYER-PROB-*`), legacy agent names, legacy datapack names, or cut concepts may reside.*

---

## 1. Consolidated Review Item Register

### 1.1 Open Questions & Architecture Decisions (`OQ-01` to `OQ-16`)

| ID | Topic / Open Question | Original Concern | Resolution in Quiet Hours v2.0 |
| :--- | :--- | :--- | :--- |
| **OQ-01** | **Meko Identity & Key Separation** | How to prevent marketing agents from reading raw support ticket text or exfiltrating PII? | Implemented dual-identity model: `MEKO_OWNER_API_KEY` (Ingestion & Human Gate) and `MEKO_AGENTS_API_KEY` (5 marketing agents). Agents receive a provable 403 Forbidden denial on `raw-tickets-dp`. |
| **OQ-02** | **Token Consumption Tracking** | How to track token costs across multi-agent bidding and evaluation? | Integrated Meko's `track_token_usage` primitive. Computed tokens per conversion as an explicit efficiency metric on the evaluation board. |
| **OQ-03** | **Arbiter Allocation Mechanism** | Should the Arbiter use auction economics, ratio efficiency, or net value? | Rejected auction economics and ratio-based efficiency; selected deterministic net score: $\text{Score} = \text{expected\_value} - \text{attention\_cost}$. Score must be positive ($\text{Score} > 0$) to dispatch, otherwise nothing is dispatched (non-dispatch is logged). |
| **OQ-04** | **Pre-Send Dispatch Latency** | Can pre-send checks query context without creating noticeable dispatch delay? | Pre-Send Guard executes a direct, indexed query against `support_tickets_sanitized` in AMP Postgres with `statement_timeout = '800ms'`. Normal latency is sub-50ms. |
| **OQ-05** | **Fail-Closed Safety Contract** | What happens if the database or context call times out at dispatch? | Pre-Send Guard defaults to `FAIL_CLOSED`. Winning bid transitions to `FAIL_CLOSED`; dispatch is aborted, preventing accidental tone-deaf sends. |
| **OQ-06** | **Service vs. Marketing Message Priority** | Will quiet hours or attention limits accidentally suppress critical security or billing alerts? | Established inviolable category hierarchy: $\text{service} \succ \text{transactional} \succ \text{marketing}$. Service notices bypass the Arbiter completely. Category tags come strictly from source systems. |
| **OQ-07** | **Structured vs. Free-Text Learnings** | Should agents write prose summaries or structured policies? | Prohibited free-text prompt summaries. All lessons are structured JSON policies (`policy_json`) validated by schema, with statistical confidence and supporting customer IDs. |
| **OQ-08** | **Learning Retirement & Evidence Decay** | How do lessons retire when historical evidence becomes obsolete or invalid? | Established mathematical $k$-support threshold ($k=5$). When supporting customer count falls below $k$, the lesson is automatically demoted in the authoritative `active_lessons` view. |
| **OQ-09** | **Right-to-Forget Pipeline** | How does customer deletion impact collective agent memory? | Implemented `Forget(customer_id)` as a customer source revocation: logged in `revocations` table; dependent lessons are demoted in `active_lessons` view without rolling back collective knowledge. |
| **OQ-10** | **Prompt Injection Quarantine** | How to prevent adversarial text in support tickets from hijacking copy agents? | Quarantined raw ticket text in `raw-tickets-dp` with 403 agent lockout. Non-LLM hydrator validates placeholder whitelist (`first_name`, `company_name`), rejecting unknown tokens. |
| **OQ-11** | **Confounder Modeling in Simulation** | How to prove the Analyst Agent doesn't learn naive, circular correlations? | Embedded Simpson's Paradox (tenure confounding channel lift) in outcome simulator. Analyst Agent must execute tenure-stratified SQL to avoid learning false channel rules. |
| **OQ-12** | **Evaluation Split & Statistical Power** | Was the initial 45-customer evaluation split sufficient to prove learning? | Scaled synthetic population to 500 customers (450 treatment / 50 sealed holdout manifest in Meko). Evaluated primary learning lift on treatment customers across 20 random seeds using Common Random Numbers (CRN). |
| **OQ-13** | **Lineage-Based Revocation Engine** | Does deleting memories in Meko guarantee deterministic enforcement across agents? | Established lineage revocation in AMP Postgres as the single governance action: `revoke(source_hash)` demotes dependent lessons in `active_lessons` view; filtering is strictly enforced in code. |
| **OQ-14** | **Holdout Snooping Prevention** | How to prevent agents from inspecting holdout assignments or tailoring bids to test cohorts? | Quarantined holdout assignments into an unreadable manifest artifact in Meko `raw-tickets-dp` using HMAC-SHA256 secret key; removed `split_group` from sanitized agent views (`customers_sanitized` and `campaign_outcomes_public`). |
| **OQ-15** | **Inter-Stage Handoff Overhead** | Does passing full JSON bid payloads between agents bloat prompt tokens? | Implemented hash-only handoff: pipeline stages pass only SHA-256 artifact hashes (`artifact_sha256`); agents fetch artifacts only if the hash was passed in the run trace. |
| **OQ-16** | **Database-Layer Access Auditing** | How to verify that database grants strictly enforce data-class isolation? | Labeled every column in DDL with `-- PUBLIC`, `-- AGGREGATE`, or `-- RESTRICTED`. Agents access only views exposing `PUBLIC` and `AGGREGATE` columns; base tables are explicitly revoked. |

---

### 1.2 Gap Analysis & Remediation (`GAP-01` to `GAP-14`)

| ID | Identified Architectural Gap | Risk / Senior Judge Failure Mode | Remediated Architectural Specification |
| :--- | :--- | :--- | :--- |
| **GAP-01** | **Undefined Arbiter Economics** | Free-form LLM arbiter could hallucinate winners or vary decisions across runs. | Implemented strictly deterministic Arbiter algorithm in code: reproducible ranking by Net Score, expected value, and lexical bid ID. |
| **GAP-02** | **Missing Pre-Send Guard Race Condition** | Tickets arriving between planning (T-24h) and dispatch (T-0 ms) slipped through. | Split pipeline into Plan Phase (T-24h) and Dispatch Phase (T-0 ms). Authoritative database check intercepts late-arriving friction at T-0 ms. |
| **GAP-03** | **Unbounded Placeholder Hydration** | Generative agents handling raw PII risked prompt exfiltration and data leaks. | Created non-LLM regex hydrator with strict whitelist (`first_name`, `company_name`). Hydrated text written strictly to isolated `dispatch_log`. |
| **GAP-04** | **Unstratified Analytical Queries** | Analyst Agent learning spurious correlation that in-app channels always win. | Analyst Agent executes tenure-stratified SQL queries isolating Simpson's Paradox before proposing lesson candidates. |
| **GAP-05** | **Lack of Defined Human Gate Feedback** | Rejections had no machine-interpretable effect on subsequent agent runs. | Defined 4 fixed rejection reasons (`confounded_data`, `off_brand`, `too_aggressive`, `stale_context`), each programmatically modifying subsequent Analyst runs. |
| **GAP-06** | **Circular Simulator Validation** | Agent evaluation evaluated against the same rules used to generate bids. | Built ground-truth log-odds generative simulator with published parameters, Common Random Numbers (CRN), and held-out test splits. |
| **GAP-07** | **Undefined Right-to-Forget Mechanics** | Memory retention violated privacy principles if deleted users remained in support sets. | Defined explicit relational purge and lineage revocation in `Forget(customer_id)` with demotion in `active_lessons` view. |
| **GAP-08** | **Over-Suppression Penalty Missing** | Gating models could achieve 0 tone-deaf sends by simply blocking all messages. | Added explicit tracking of false-positive over-suppression (lost revenue from blocking routine P3 queries). |
| **GAP-09** | **Unverified Meko Cloud Latency Assumptions** | Assuming Meko and Postgres operations succeed instantaneously without evidence. | Created 10-item Day-0 Spike test battery (SPK-01 to SPK-10) with explicit pass/fail criteria and concrete fallbacks. |
| **GAP-10** | **Over-Complicated Factorial Ablation Board** | Multi-cell factorial ablation board diluted the core Challenge 04 narrative. | Replaced with focused Two-Column Evaluation Board (Memory-OFF vs. Memory-ON) on treatment customer conversion rate across 20 seeds. |
| **GAP-11** | **Reliance on Vector Deletion for Governance** | Meko search could return fragments of deleted memories or roll back entire contexts. | Implemented lineage revocation in AMP Postgres: `revoke(source_hash)` demotes dependent lessons in `active_lessons` without rolling back collective knowledge. |
| **GAP-12** | **Test Data Leakage to Marketing Agents** | Agents tailoring rules to holdout accounts would invalidate evaluation results. | Quarantined holdout accounts into a sealed manifest artifact in Meko unreadable by agents. Excluded `split_group` from sanitized agent views. |
| **GAP-13** | **Inter-Agent Token Bloat** | Passing full bid payloads in multi-agent runs risked token exhaustion and cost spikes. | Replaced full payload passing with hash-only handoffs using SHA-256 artifact hashes. |
| **GAP-14** | **Unverified Column-Level Data Boundaries** | Unlabeled database schemas could permit accidental exposure of restricted fields. | Added explicit `-- PUBLIC`, `-- AGGREGATE`, `-- RESTRICTED` labels to all DDL columns; restricted base tables from `analyst_ro`. |

---

### 1.3 Marketer Persona Review (`M1` to `M7`)

* **M1 (Control vs. Autonomy):** Marketers must retain veto power over autonomous outreach. *Resolution:* Implemented persistent Human Promotion Gate; agents cannot promote lessons to memory without marketer approval.
* **M2 (Tone-Deaf Message Prevention):** Sending sales pitches during support crises is catastrophic for brand reputation. *Resolution:* Pre-Send Guard blocks promotional sends at T-0 ms upon active P1/P2 tickets.
* **M3 (Frequency Fatigue):** Traditional frequency caps are too coarse. *Resolution:* Introduced weekly attention budget ($B_c = 2.0$ units) and per-bid attention costs.
* **M4 (Brand Voice Consistency):** Autonomous copy agents can deviate from voice guidelines. *Resolution:* `brand-playbooks-dp` provides authoritative voice rules, writable only by owner key.
* **M5 (Unusable Rejection Feedback):** Saying "no" to an AI recommendation should teach it why. *Resolution:* Implemented 4 fixed rejection reasons that alter future Analyst SQL and context.
* **M6 (Over-Suppression Cost):** Overly cautious blocking destroys revenue. *Resolution:* Modeled and displayed false-positive over-suppression on the evaluation board.
* **M7 (Transparent Loss Explanations):** Marketers must understand why specific campaigns didn't send. *Resolution:* Arbiter generates templated, human-readable explanations for all losing bids using 10 outcome codes.

---

### 1.4 Hacker / Technical Persona Review (`H1` to `H14`)

* **H1 (Agent Cap Enforcement):** Unbounded agent proliferation leads to latency and cost spirals. *Resolution:* Strict ceiling of exactly five agents; all infrastructure services are deterministic code.
* **H2 (Meko Datapack Lockdown):** Enforce cryptographic/server-level separation of sensitive data. *Resolution:* Agent identity receives 403 Forbidden on `raw-tickets-dp`.
* **H3 (Postgres View Security):** Agents querying views might bypass table-level grants. *Resolution:* All sanitized views created `WITH (security_invoker = true)` and sensitive base tables explicitly revoked from `analyst_ro`.
* **H4 (Sub-Second Latency Contract):** Dispatch safety checks cannot wait for LLM inference. *Resolution:* Pre-Send Guard runs direct SQL with an 800ms statement timeout.
* **H5 (Fail-Closed Default):** Network drops must never fail open. *Resolution:* Any timeout or connection error automatically aborts dispatch with `FAIL_CLOSED`.
* **H6 (Template Injection Defense):** Prevent user input from breaking prompt templates. *Resolution:* Regex validation against non-whitelisted placeholders.
* **H7 (PII Sanitization in Analytics):** Analytics queries must not see raw customer emails. *Resolution:* PII stored strictly in `customers_pii` and hydrated text stored in `dispatch_log`, both inaccessible to `analyst_ro`.
* **H8 (Deterministic Winner Selection):** Winner selection must be reproducible across test runs. *Resolution:* Arbiter ranks by Net Score, breaking ties by expected value and ascending lexical `bid_id`.
* **H9 (Idempotent Dispatch):** Prevent duplicate sends during retry loops. *Resolution:* Dispatches use `idempotency_key = sha256(run_id + customer_id + cycle + channel)`.
* **H10 (Common Random Numbers):** Comparative evaluations must not suffer from random noise variance. *Resolution:* Simulator uses CRN to apply identical stochastic draws across comparative seeds.
* **H11 (Structured Learning Schema):** Learnings must be parseable and machine-executable. *Resolution:* Enforced JSON schema with rule conditions, actions, scopes, and source artifact hashes.
* **H12 (Automated $k$-Support Retirement):** Learnings must expire when support counts drop. *Resolution:* Authoritative `active_lessons` view filters out lessons with support count $< k$.
* **H13 (Zero Chat UI Crutch):** Avoid building conversational wrappers around operational tasks. *Resolution:* Full system operates via structured REST endpoints, SSE streams, and dashboard UI.
* **H14 (Pure Specification in Design):** TDD must contain pure specifications, not pseudo-code or runnable scripts. *Resolution:* TDD.md specifies algorithms in structured prose, DDL, and tabular definitions.

---

### 1.5 Buyer Persona Review (`B1` to `B9` & `BUYER-PROB-1` to `BUYER-PROB-8`)

* **B1 / BUYER-PROB-1 (Static Frequency Rules Don't Know the Customer):** Addressed by attention arbitration treating customer attention as a dynamic scarce budget.
* **B2 / BUYER-PROB-2 (Tone-Deaf Campaigns During Crisis):** Addressed by authoritative T-0 ms Pre-Send Guard.
* **B3 / BUYER-PROB-3 (Partner Channel Conflict):** Addressed by `BLOCKED_OWNERSHIP` automatically intercepting direct marketing to partner accounts.
* **B4 / BUYER-PROB-4 (Next Month Forgets This Month):** Addressed by structured lessons promoted to Meko shared memory across cycles.
* **B5 / BUYER-PROB-5 (Black-Box AI Recommendations):** Addressed by complete loss logging and transparent Net Score ranking.
* **B6 / BUYER-PROB-6 (Regulatory Privacy & Lineage Revocation):** Addressed by `Forget(customer_id)` and `revoke(source_hash)` with automated demotion in `active_lessons` view.
* **B7 / BUYER-PROB-7 (Vendor Lock-in & Brittle Hardcoding):** Addressed by standard SQL schemas in embedded AMP Postgres and JSON schemas.
* **B8 / BUYER-PROB-8 (Unprovable Governance Claims):** Addressed by live Meko 403 Forbidden verification and seeded poisoned ticket quarantine.
* **B9 (Conference Demo Reliability):** Addressed by sub-second "Recorded Real Run" replay mode toggle in the UI.

---

## 2. Register of Considered and Cut Concepts

The following concepts, agents, datapacks, and mechanisms were explored during earlier design iterations and subsequently cut or rejected. They reside solely in this historical register:

### 2.1 Cut Agent Roles
- `Ingestor`: Replaced by deterministic Python script and SQL DDL loader.
- `Copy agent`: Replaced by bidding agents authoring their own subject and body drafts.
- `Channel agent`: Channel selection folded into bidding agent declarations (`channel` enum).
- `Segmentation agent`: Replaced by deterministic cohort assignment from customer enum attributes.
- `customer-side agent`, `cross-model red-team agent`: Excluded to enforce a strict 5-agent ceiling.

### 2.2 Cut Datapack Names
- `DP-Vault`: Merged into `raw-tickets-dp` under strict owner-only access.
- `DP-Studio`: Replaced by `brand-playbooks-dp` and `campaign-ops-dp`.
- `DP-Ledger`: Replaced by embedded AMP PostgreSQL database in `campaign-ops-dp`.

### 2.3 Cut Mechanism Names & Legacy Codes
- `BLOCKED_OWNERSHIP_LEGACY`: Replaced by standardized `BLOCKED_OWNERSHIP` outcome code.
- `BLOCKED_PRE_SEND_GUARD`: Replaced by standardized `BLOCKED_POLICY` code.

### 2.4 Cut Concepts, Frameworks & "Wow" Proposals
- **Auction Economics & VCG Mechanisms:** Vickrey-Clarke-Groves auctions and bidding economics were evaluated for message slot pricing but rejected in favor of deterministic net value scoring ($\text{Score} = \text{expected\_value} - \text{attention\_cost}$).
- **Hindsight Regret & Calibration Audits:** Complex regret modeling and Brier scores were rejected as over-engineered and replaced by empirical bootstrap conversion lift across treatment customers.
- **Scored Silence:** Modeling silence as a scored action was rejected; non-dispatch is simply logged as `NO_POSITIVE_BID`.
- **Attention Receipts as a Product:** Customer-facing attention receipts were cut to keep focus on enterprise marketing arbitration.
- **Quiet-Hours Clock & Memory Half-Life:** Exponential memory decay and time-of-day clocks were cut in favor of explicit $k$-support thresholds and rolling 7-day budget windows.
- **Exclusivity Leases & Incident Circuit Breakers:** Redundant with deterministic Arbiter priority hierarchy and T-0 ms Pre-Send Guard.
- **Jurisdiction YAML Packs & Database Branching:** Cut to avoid unnecessary infrastructure complexity.
- **Git / PR Review Framing:** Cut in favor of native Meko `memory_promote` and Postgres `active_lessons` views.
- **Chat-First Interface & Ask Tact Chat:** Completely removed; Quiet Hours operates strictly as an operational control room dashboard with REST/SSE endpoints.
- **Public-Health & School Notifications:** Removed to keep focus strictly on B2B SaaS lifecycle marketing.
- **Factorial Ablation Board:** Multi-cell factorial matrices were cut in favor of the clean Two-Column Evaluation Board.
- **Dynamic-Model Metaphor Concepts:** All speculative concepts—including Golem, Contagion, Differential, Readback, Alibi, Chiasmus, Synesthesia, Talmud, Damnatio, Kintsugi, Tulpa, REM, Samsara, Antimatter, Bicameral, Palimpsest, and similar "wow" proposals—were rejected in favor of grounded, verifiable Meko primitives.
- **Constraint Solvers & Bayesian State Matrices:** Replaced by deterministic linear algebra and SQL views.
- **Agent-Based Market Simulation:** Replaced by closed-form log-odds regression simulation with Common Random Numbers.
- **Conformal Prediction & CATE Estimation:** Replaced by standard difference-in-means with percentile bootstrap 95% confidence intervals.
- **Differential Privacy & Contradiction Linters:** Replaced by column-level SQL isolation and the typed Grounding Gate.
- **Cross-Department Baton Passes & Cross-Model Reviews:** Excluded to preserve strict 5-agent bounded architecture.
