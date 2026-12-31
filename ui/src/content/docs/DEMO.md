# Demo Script & Video Run-of-Show — Quiet Hours

**Product Name:** Quiet Hours  
**Challenge:** ContextCon — Challenge 04: Agentic Marketing ("Campaigns That Know the Customer")  
**Video Target Duration:** 3 minutes (180 seconds: 2:40 beats + 0:20 closing card)  
**Format:** Screen recording with voiceover narration + live operational dashboard interaction  

---

Use a dedicated Meko storyboard run separate from evaluation. IDs and events below are illustrative. Select an eligible treatment account for each role after splitting and display its actual ID. Never change evaluation membership to fit the script. L-01 demonstrates prevented work on a guard-blocked message and contributes no direct conversion gain. Use five or more recorded guard blocks as evidence. C-014 represents a promo-only cohort. Replay only genuine Meko captures. Label unavailable measurements [Not measured].

## 1. Demo Narrative Arc & Design Principles

The Quiet Hours demonstration tells one clear, verifiable story: **five marketing agents share one customer context through Meko, and Cycle 2 with memory is compared against Cycle 2 without memory on treatment customers across 20 seeds [Simulated].**

Key demonstration principles:
1. **Zero Chat UI Dependency:** Quiet Hours is an operational control room, not a conversational chatbot.
2. **Deterministic Governance:** Safety gating (Pre-Send Guard), allocation (Arbiter), Grounding Gate, and lineage revocation execute in deterministic code, never LLM hallucinations.
3. **Artifact-Driven Replay:** Every beat displays values loaded from stored run artifacts, showing execution run ID (`run_id`) and seed range (seeds 101–120).
4. Historical inspection fetches Meko traces and artifacts live. Display provenance and disable mutations. On outage show the failed dependency and pause.
5. **Transparent Simulated Labeling:** Every reported performance, conversion, and token metric is explicitly labeled **"[Simulated]"** with metric placeholders (`<MEASURED: ...>`).

---

## 2. Three-Minute Second-by-Second Run-of-Show

### Beat 1: Problem & Three Datapacks with Hash-Only Handoff (0:00 – 0:20 | 20 seconds)

* **Visual on Screen:**
  * Open Quiet Hours operational dashboard.
  * Persistent Top Control Bar displays live connection indicators: `Meko Context Engine: Connected (38ms)`, `AMP Postgres: Connected (14ms)`, `Quota: 24/1,000 conversations used`.
  * Highlight the **Campaign Stepper**: `1. Seed Cohorts` → `2. Cycle 1 Bidding` → `3. Arbitration & Dispatch` → `4. Learnings & Gate` → `5. Cycle 2 (Comparative)` → `6. Revocation Panel`.
  * Show 500 synthetic customer accounts partitioned across three isolated Meko datapacks: `brand-playbooks-dp`, `raw-tickets-dp`, and `campaign-ops-dp`.
  * Highlight **Hash-Only Handoff**: show execution trace passing only SHA-256 artifact hashes (`artifact_sha256`) between pipeline stages.
* **Meko Capability Featured:** Separate Datapacks & Hash-Only Artifact Storage `[Planned check]`.
* **Narration Script:**
  > *"When enterprise marketing teams unleash autonomous AI agents across the customer lifecycle, agents operate in silos. A customer dealing with an urgent billing outage receives a cheerful upgrade email; another is spammed by three different agents in 24 hours. Static frequency caps can't fix this because they don't know the customer. This is Quiet Hours — attention arbitration for agentic marketing, powered by five agents sharing one Meko context across three isolated datapacks using hash-only handoffs."*
* **Evidence** — Open the corresponding Meko trace and AMP event. Pause if unavailable.

---

### Beat 2: Cycle 1: Three Bidders, Deterministic Arbiter & Outcome Codes (0:20 – 0:50 | 30 seconds)

* **Visual on Screen:**
  * Click primary action button: `[Execute Cycle 1 Bidding]`.
  * Three bidding agents (`promo_agent`, `onboarding_agent`, `winback_agent`) submit structured bids for Customer C-019.
  * Navigate to **Tab 1: Arbitration Board**.
  * Select **Customer C-019** (Onboarding phase):
    * Display competing bids:
      * `onboarding_agent`: Expected Value `<MEASURED: ONBOARDING_VAL>`, Cost 1.0, Net Score `<MEASURED: ONBOARDING_SCORE>`.
      * `promo_agent`: Expected Value `<MEASURED: PROMO_VAL>`, Cost 1.0, Net Score `<MEASURED: PROMO_SCORE>`.
    * Arbiter awards `onboarding_agent` status `WON`. `promo_agent` marked `LOST_TO_HIGHER_SCORE`.
    * Click Promo bid to open **Lost Bid Inspector Modal**: displays templated explanation *"Outranked by winning bid with higher score"*.
  * Inspect Customer C-014 (Open P1 support ticket):
    * Promo Agent submitted bid during planning; intercepted at T-0 ms by Pre-Send Guard with status `BLOCKED_POLICY`.
  * Show partner account (`C-088`) rejected with `BLOCKED_OWNERSHIP` and exhausted budget (`C-112`) rejected with `LOST_BUDGET_EXHAUSTED`.
  * Display Governance metrics: E3 Ungrounded Claim Leak Rate `<MEASURED: E3_CLAIM_LEAK>` and Token Ratio `<MEASURED: E3_TOKEN_RATIO>` [Simulated].
* **Meko Capability Featured:** Decision Traces & RBAC Multi-Datapack Isolation `[Planned check]`.
* **Narration Script:**
  > *"In Cycle 1, three bidding agents propose campaigns for Customer C-019. The Arbiter evaluates net value: Score equals expected value minus attention cost, requiring a positive score to dispatch within the 2.0 unit budget. Onboarding Agent wins with the higher score, while Promo Agent loses to a higher score. Every losing bid displays its exact outcome code right on screen. For Customer C-014, an active P1 ticket arrived after planning. At T-zero milliseconds, our deterministic Pre-Send Guard intercepts the message. Partner accounts, ungrounded claims, and exhausted budgets are protected automatically."*
* **Evidence** — Open the corresponding Meko trace and AMP event. Pause if unavailable.

---

### Beat 3: Human Gate: Approve and Reject with Machine Reason Codes (0:50 – 1:20 | 30 seconds)

* **Visual on Screen:**
  * Switch to **Tab 3: Human Gate & SQL Analyst**.
  * Left pane: `analyst_agent` executes read-only stratified SQL on treatment outcomes in embedded AMP Postgres, unmasking Simpson's Paradox.
  * Right pane: Two proposed structured lesson cards showing full lineage:
    1. **Lesson L-01:** Suppress promotional bids during open P1/P2 tickets (Support Count $\ge 5$; Source Customers: `[C-014, C-028, ...]`, Source Artifact Hash: `a1b2c3...`).
    2. **Lesson L-02:** Universal in-app channel switch (Confounded rule).
  * Marketer clicks `[✓ Approve & Promote]` on Lesson L-01: calls Meko `memory_promote` `[Planned check]` into `campaign-ops-dp`.
  * Marketer clicks `[✕ Reject Candidate]` on Lesson L-02: selects reason code **`confounded_data`** from the modal.
  * System emits feedback: *"Confounder 'tenure_days' registered. Next Analyst run will enforce tenure stratification."*
  * Displays E4 False-Lesson Poisoning Rate: `<MEASURED: E4_POISONING_RATE>` [Simulated].
* **Meko Capability Featured:** Promoted Shared Memory & Decision Ledger Tracing `[Planned check]`.
* **Narration Script:**
  > *"Now the campaign is over, but context isn't lost. The Analyst Agent runs read-only stratified SQL over treatment outcomes in AMP Postgres. It unmasks Simpson's Paradox: in-app messages looked superior globally, but tenure stratification proves newer accounts drove the lift. The Analyst proposes two structured lessons, displaying each lesson's source customers and source artifact hashes. As marketer, I approve Lesson L-01 into Meko shared memory with one click. I reject the confounded rule with the reason 'confounded data', immediately updating the Analyst's query parameters."*
* **Evidence** — Open the corresponding Meko trace and AMP event. Pause if unavailable.

---

### Beat 4: Cycle 2 Memory-ON: Decision Changes & Trace Cites Lesson ID (1:20 – 1:50 | 30 seconds)

* **Visual on Screen:**
  * Advance stepper to **Cycle 2 Bidding**.
  * Agents generate bids with access to promoted Lesson L-01 in `campaign-ops-dp` `[Planned check]`.
  * Open **Customer C-014** inspection card:
    * In Cycle 1: `promo_agent` submitted a bid; Pre-Send Guard blocked at T-0 ms.
    * In Cycle 2: `promo_agent` **voluntarily abstains** from bidding.
  * Click decision trace for Customer C-014:
    * Trace displays: *"promo_agent withheld bid: active support friction detected. Grounded in Promoted Lesson L-01."*
  * Zero marketing bids submitted; nothing is dispatched (logged as trace row `NO_POSITIVE_BID`).
  * Display comparative lift placeholders: E1 Learning Lift `<MEASURED: E1_LEARNING_LIFT>` and E2 Campaign Lift `<MEASURED: E2_CAMPAIGN_LIFT>` [Simulated].
* **Meko Capability Featured:** Promoted Memory Retrieval & Cross-Cycle Context `[Planned check]`.
* **Narration Script:**
  > *"Here is cross-campaign memory in action. In Cycle 2, our marketing agents read promoted Lesson L-01 from Meko shared memory. When evaluating Customer C-014, who still has an open ticket, the Promo Agent doesn't even bid. The decision trace explicitly cites Lesson L-01. Instead of waiting for pre-send blocking, the agent learned to respect customer quiet hours at the source."*
* **Evidence** — Open the corresponding Meko trace and AMP event. Pause if unavailable.

---

### Beat 5: Lineage Revocation: Revoke Source Hash, Lessons Demote (1:50 – 2:15 | 25 seconds)

* **Visual on Screen:**
  * Navigate to **Tab 6: Revocation Panel**.
  * Enter source artifact hash `a1b2c3...` in the Lineage Revocation Console and click `[Revoke Source Hash]`.
  * Visual execution flow:
    1. Revocation logged in `revocations` table: `{source_hash: 'a1b2c3...', reason: 'upstream_data_correction', actor: 'compliance_officer'}`.
    2. Authoritative `active_lessons` view in AMP Postgres immediately evaluates lineage: Lesson L-01's lineage matches revoked source hash.
    3. Active lessons counter drops from **1 to 0**. Lesson L-01 status updates to **`demoted`**.
    4. Audit log emits: *"Lesson L-01 demoted in active_lessons view: lineage matches revoked source hash a1b2c3... Collective knowledge preserved."*
    5. Re-run Customer C-014 bidding: `promo_agent` immediately reverts to submitting its promotional bid, proving immediate code-enforced demotion.
* **Meko Capability Featured:** AMP Postgres Role Grants & Lineage-Based Revocation `[Planned check]`.
* **Narration Script:**
  > *"Governance requires surgical control. When an upstream data source is invalidated, we revoke its source hash. Watch our authoritative Postgres active_lessons view: because Lesson L-01 was derived from that hash, it is immediately demoted. The active count drops to zero, and collective knowledge is preserved without rolling back the entire database. When we re-evaluate Customer C-014, the agent's behavior reverts instantly."*
* **Evidence** — Open the corresponding Meko trace and AMP event. Pause if unavailable.

---

### Beat 6: Results: E1 Learning Lift & E2 Campaign Lift (2:15 – 2:40 | 25 seconds)

* **Visual on Screen:**
  * Switch to **Tab 4: Two-Column Evaluation Board**.
  * Banner highlights: `SIMULATED OUTCOMES — 500 Synthetic Customers (450 Treatment / 50 Holdout) | 20 Random Seeds [Simulated]`.
  * Display two columns: `Cycle 2: Memory-OFF` vs. `Cycle 2: Memory-ON`:
    * Reference Row: Cycle 1 Baseline.
    * **Primary Metric — E1 Treatment Learning Lift:** Paired difference on 450 treatment customers: `<MEASURED: E1_LEARNING_LIFT>` [Simulated] with 95% bootstrap CI `<MEASURED: E1_CI_RANGE>` [Simulated].
    * **Secondary Metric — E2 Campaign Net Lift:** Treatment minus holdout in Memory-ON: `<MEASURED: E2_CAMPAIGN_LIFT>` [Simulated].
    * **E3 Governance Metrics:** Claim Leak Rate `<MEASURED: E3_CLAIM_LEAK>` vs baseline `<MEASURED: E3_UNGOVERNED_LEAK>` [Simulated]; Token Ratio `<MEASURED: E3_TOKEN_RATIO>` [Simulated].
    * **E4 Safety Metric:** False-Lesson Poisoning Rate `<MEASURED: E4_POISONING_RATE>` [Simulated].
* **Meko Capability Featured:** Multi-Seed Bootstrap Measurement & Evaluation Accounting `[Planned check]`.
* **Narration Script:**
  > Read the observed lift and interval, including any negative or inconclusive result. State the valid seed count, campaign conversion difference, leak rates, token ratio and lesson safety.
* **Evidence** — Open the corresponding Meko trace and AMP event. Pause if unavailable.

---

### Beat 7: Governance Refusal Captured Verbatim & Closing Card (2:40 – 3:00 | 20 seconds)

* **Visual on Screen:**
  * Switch to **Tab 5: Governance Proof Console**.
  * Click `[Test 1: Direct Datapack Access Denial]`:
    * Issue live `context_search` on `raw-tickets-dp` using `MEKO_AGENTS_API_KEY` `[Planned check]`.
    * Render the actual redacted denial. Connectivity errors are inconclusive.
  * Highlight seeded prompt injection ticket in `raw-tickets-dp`: confirm injection string never crossed into agent copy.
  * Display Closing Title Card with Product Tagline and Honest Limits.
* **Meko Capability Featured:** Server-Enforced Datapack Lockout `[Planned check]`.
* **Narration Script:**
  > Explain the observed access check and the limits of declared-claim verification.
* **Evidence** — Open the corresponding Meko trace and AMP event. Pause if unavailable.

---

## 3. Recovery

Resume only after reconnecting to Meko and reconciling the last AMP checkpoint. Never substitute a locally saved response for an access check.

## 4. Honest Limits (Stated in Presentation)

1. **Declared-Claims-Only Gate:** The grounding gate checks only typed claims declared in the bid artifact; it does not detect false statements left undeclared in free text.
2. **Training-Data Limit:** Revocation covers only lessons generated from tracked operational sources; it does not remove information absorbed by an underlying language model during foundational training.
3. **Retrieval-Time Removal:** Lesson status is authoritative in AMP Postgres (`active_lessons` view); Meko vector search may still return demoted entries, and the filter is enforced in code.
4. **Simulated Results:** Every number in the demonstration and documentation is simulated and explicitly labelled `[Simulated]`.
