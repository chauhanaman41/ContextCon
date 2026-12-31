# Quiet Hours architecture

## 1. Execution boundaries

Next.js dashboard → loopback FastAPI → Python orchestrator → Meko Cloud MCP and AMP. Four bidders and one analyst receive filtered data through narrow functions. No model sees credentials or arbitrary tools. Use separate Meko users, an owner and a restricted Viewer on brand and ops with no raw membership. Enforce per-agent and per-run permissions in the adapter. A second key for the owner does not establish separation.

| Resource | Owner service | Restricted adapter |
| --- | --- | --- |
| brand-playbooks-dp | Maintain versioned rule registry and knowledge documents | Read approved brand knowledge |
| raw-tickets-dp | Ingest synthetic tickets and sealed manifest | Denied |
| campaign-ops-dp | Upload validated artifacts, promote approved rules and report usage | Fetch authorized artifacts and approved knowledge |
| PostgreSQL | Scoped services per TDD §1 | Analyst receives only grouped treatment evidence |

## 2. Execution flow

Seed privately → build aggregate cohort manifests → collect proposals → expand and rank → recheck and simulate dispatch → measure → review evidence → fork Cycle 2 → evaluate and export. Every run has an immutable config hash, seed, model digest, prompt hashes and parent. Bind artifacts to run, effective context and arm. No automatic learning or transcript capture into shared agent context.

[Meko MCP reference](https://docs.mekodata.ai/reference/mcp-server/) governs tool names and permissions. Connect via streamable HTTP using the configured endpoint, discover schemas via tools/list and specify datapack_id explicitly. Use knowledgebase_search for brand and promoted content. Use context_search only for scoped diagnostics, since it mixes sources. Owner performs artifact_put after validation, restricted adapter performs artifact_get subject to trace checks. Owner calls memory_add then memory_promote on its own memory. Poll knowledgebase_search up to 30 seconds for indexing. Keep pending on timeout and reconcile before retry. Treat PostgreSQL as authoritative for active state. Require track_token_usage on Meko traces and link receipts in AMP. Never treat missing usage as zero.

[API keys](https://docs.mekodata.ai/use-meko/api-keys/) stay server-side. For [AMP](https://docs.mekodata.ai/use-meko/amp/) use a dedicated database and TLS-verified SQL connection via an allowlisted writer endpoint for the host IP. Never expose the database broadly. Block execution if AMP privileges or SQL features are insufficient. Follow the [Meko runtime contract](MEKO.md) for all stages.

## 3. Day-zero acceptance checks

Require all checks on Meko Cloud before creating campaigns. Record redacted results as ops artifacts with deployment and tool schema hashes. Missing evidence blocks readiness.

| ID | Required observation | Failure behavior |
| --- | --- | --- |
| SPK-01 | Both identities connect, owner exposes required MCP tools | Block readiness |
| SPK-02 | Owner reads synthetic raw sentinel, restricted search and known-hash read explicitly denied | Block connected runs on success or inconclusive denial |
| SPK-03 | Demoted sentinel excluded from final model input even if returned by search | Stop memory-enabled runs. No physical deletion test |
| SPK-04 | Successful search for unique artifact-only sentinel returns no content | Block until artifact isolation is established |
| SPK-05 | Owner upload, authorized read, byte hash match, unknown trace hash denied | Block artifact processing and report latency |
| SPK-06 | Owner promotes synthetic rule and Viewer can retrieve indexed rule | Leave approved inactive and retry reconciliation |
| SPK-07 | Restricted adapter rejects uploads, promotion, deletion and raw access | Disable adapter |
| SPK-08 | SQL access tests pass and mixed cohort fixture excludes holdouts | Stop affected database path |
| SPK-09 | Recover synthetic probe conversation, artifact and usage receipt after worker restart using AMP references | Block execution until recovery works |
| SPK-10 | Measure usage and throttling over 20 synthetic operations | Honor Retry-After, max three retries for reads, pause on exhausted quota |

## 4. User Interface Specification

The Quiet Hours web interface is an operational control room built with Next.js, React, and Tailwind CSS. It communicates via REST and Server-Sent Events (`/api/v1/events`). It does **not** rely on a conversational chat UI.

All indicator numbers are illustrative. Enable replay only for captured, redacted runs with matching provenance.

### 4.1 Persistent Top Control Bar
* **Header Left:** Quiet Hours logo + tagline (*"Attention arbitration for agentic marketing teams"*).
* **Live System Status Indicators:**
  * `Meko Context Engine: Connected (38ms)`
  * `AMP Postgres: Connected (14ms)`
  * `Quota Monitor: 24/1,000 conversations used`
* **Campaign Stepper:**
  `1. Seed Cohorts` → `2. Cycle 1 Bidding` → `3. Arbitration & Dispatch` → `4. Learnings & Gate` → `5. Cycle 2 (Comparative)` → `6. Revocation Panel`
* **Header Right:**
  * `[Recorded Real Run: OFF/ON]` Toggle: Read-only inspection via Meko conversation_get, artifact_get and AMP. Disable on outage.
  * Primary Action Button: Dynamically cycles based on stepper state (`[Execute Cycle 1 Bidding]` → `[Run Arbitration]` → `[Open Human Gate]` → `[Run Cycle 2 Evaluation]`).

---

### 4.2 Six Core Application Tabs

#### Tab 1: Arbitration Board
* **Customer Selection Strip:** Filter by customer segment (`Active Support Friction`, `Stalled Onboarding`, `Post-Resolution`, `Healthy Expansion`, `Partner-Owned`).
* **Bid Comparison Table:** Displays all competing bids submitted for the selected customer:
  * Columns: `Agent`, `Offer Type`, `Channel`, `Expected Value (units)`, `Attention Cost`, `Score (Value - Cost)`, `Status Badge`.
  * Status Badges (The 10 Settled Codes):
    * `WON` (Green checkmark)
    * `LOST_SCORE_NOT_POSITIVE` (Gray with non-positive indicator)
    * `LOST_BUDGET_EXHAUSTED` (Amber with budget indicator)
    * `LOST_TO_HIGHER_SCORE` (Gray with score gap indicator)
    * `BLOCKED_UNGROUNDED` (Red with ungrounded claim indicator)
    * `BLOCKED_POLICY` (Blue with policy tag)
    * `BLOCKED_OWNERSHIP` (Purple with partner badge)
    * `BLOCKED_HOLDOUT` (Dark Gray with holdout shield)
    * `BYPASS_SERVICE_EXEMPT` (Cyan with service shield)
    * `FAIL_CLOSED` (Dark Red with timeout warning)
* **Lost Bid Inspector Modal:** Clicking any losing bid reveals the templated explanation (e.g., *"Lost to higher score: Winning score <MEASURED: WIN_SCORE> vs. <MEASURED: LOST_SCORE>"*).
* **Grounding Inspector:** Displays verified typed claims vs. blocked claims.

#### Tab 2: Customer Attention Ring
* **Visual Attention Gauge:** Radial progress gauge visualizing each customer's 7-day rolling attention budget:
  * Green arc: Remaining available attention budget (e.g., `1.0 / 2.0 units`).
  * Orange arc: Consumed marketing attention budget.
  * Blue arc: Protected service touchpoints (logged as `BYPASS_SERVICE_EXEMPT`, not deducted from marketing allowance).
* **Rolling 7-Day Timeline:** Chronological feed showing every touchpoint received across channels.

#### Tab 3: Human Promotion Gate & SQL Analyst
* **Analyst Query Viewer (Left Pane):**
  * Displays the stratified SQL query executed by `analyst_agent` on AMP Postgres.
  * Highlights the tenure-stratification block unmasking Simpson's Paradox.
* **Pending Lesson Candidate Cards (Right Pane):**
  * Displays candidate hypothesis, evidence `sql_hash`, statistical confidence (`<MEASURED: CONFIDENCE>`), `support_count` ($\ge 5$), `source_customer_ids`, `source_artifact_hashes`, and `ruled_out` alternative.
  * Action Controls:
    * `[✓ Approve & Promote]` → Queues owner promotion via `memory_promote` to `campaign-ops-dp` .
    * `[✕ Reject Candidate]` → Opens modal with **exactly four fixed reasons**:
      1. `confounded_data` (flags named confounder in next Analyst run)
      2. `off_brand` (adds brand rule to prompt context)
      3. `too_aggressive` (lowers candidate priority)
      4. `stale_context` (forces fresh query before re-proposal)
    * `[⚡ Demote / Revoke]` → Immediately demotes lesson in `active_lessons` view.

#### Tab 4: Two-Column Evaluation Board
* **Header Banner:** `SIMULATED OUTCOMES — 500 Synthetic Customers (450 Treatment / 50 Sealed Holdout) | 20 Seeds [Simulated]`.
* **Comparative Evaluation Table:**
  * **Columns:** Exactly two columns: `Cycle 2: Memory-OFF` vs. `Cycle 2: Memory-ON`.
  * **Reference Row:** `Cycle 1 Baseline` (Plan with zero lessons).
  * **Evaluated Metrics (All Labeled "Simulated", Placeholders Only):**
    * **E1: Treatment Learning Lift (Primary Metric):** Paired difference $\text{Conv}_{\text{Mem-ON}} - \text{Conv}_{\text{Mem-OFF}}$ on 450 treatment customers: `<MEASURED: E1_LEARNING_LIFT>` [Simulated].
    * **E2: Campaign Net Lift:** Treatment conversion rate minus holdout conversion rate within Memory-ON arm: `<MEASURED: E2_CAMPAIGN_LIFT>` [Simulated].
    * **E3: Ungrounded Claim Leak Rate:** `<MEASURED: E3_CLAIM_LEAK>` vs baseline `<MEASURED: E3_UNGOVERNED_LEAK>` [Simulated].
    * **E3: PII Canary Leak Rate:** `<MEASURED: E3_PII_LEAK>` vs baseline `<MEASURED: E3_UNGOVERNED_PII>` [Simulated].
    * **E3: Token Overhead Ratio:** `<MEASURED: E3_TOKEN_RATIO>` [Simulated].
    * **E4: False-Lesson Poisoning Rate:** `<MEASURED: E4_POISONING_RATE>` [Simulated].

#### Tab 5: Governance Proof Console
* **Agent View Matrix:** Interactive grid displaying exact permissions for each of the 5 agents across the 3 Meko datapacks and PostgreSQL tables. Proves that marketing agents have zero grant on `raw-tickets-dp` and `customers_pii`.
* **Live Boundary Verification Controls:**
  * `[Test 1: Direct Datapack Access Denial]` → Fires live `context_search` on `raw-tickets-dp` using `MEKO_AGENTS_API_KEY`. Render the observed redacted response and test status.
  * `[Test 2: Poisoned Ticket Boundary Test]` → Inspects seeded prompt injection ticket in `raw-tickets-dp`. Proves zero injection string leakage into agent copy.
  * `[Test 3: Placeholder Whitelist Enforcement]` → Attempts to inject `{{contact_email}}` into a template; demonstrates immediate rejection by the hydrator regex validator.

#### Tab 6: Revocation & Right-to-Forget Panel
* **Lineage Revocation Console:** Action field to execute `revoke(source_hash)` or `Forget(customer_id)`.
* **Live Execution Trace:**
  1. Show the affected source, action and audit receipt.
  2. On revoke, show direct dependents removed from retrieval. On forget, show the number of deleted customer records and remaining support per affected lesson.
  3. Display actual state changes and rerun planning against the updated active set.
