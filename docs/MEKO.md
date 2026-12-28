# Meko Cloud runtime contract

Every Quiet Hours workflow requires the configured Meko Cloud tenant. This includes development campaigns, integration tests, the ungoverned comparison, Memory-OFF, evaluation, the demo and historical inspection. Only pure unit tests and source validation run without credentials. They cannot create a campaign or supply dashboard evidence.

## Platform boundary

Meko owns the three datapacks, knowledge, shared learning, artifacts, conversations, usage traces and AMP SQL state. Python executes the five agent workflows, validation, arbitration and experiment math. Next.js renders authenticated views. The host supplies a stateless model call with schema-constrained output and usage counts through an OpenAI-compatible chat completions interface. Pin the endpoint and model for an experiment. Never grant it tools, durable memory or direct database access. No model call can proceed without a Meko trace and validated input references.

The [agent application guide](https://docs.mekodata.ai/build-agentic-apps/) describes how applications use Meko. [WorkbenchLM](https://docs.mekodata.ai/build-agentic-apps/workbench-lm/) is portal chat. Do not invent an inference endpoint or use portal automation. The [MCP reference](https://docs.mekodata.ai/reference/mcp-server/) and live tool schemas define operations. [AMP](https://docs.mekodata.ai/use-meko/amp/) provides the relational store. Use the dedicated MCP tools for all other Meko resources.

## Bootstrap

1. Configure separate [Meko identities](https://docs.mekodata.ai/use-meko/api-keys/) and private [datapacks](https://docs.mekodata.ai/use-meko/datapacks/) per ARCHITECTURE §1. Resolve all three distinct IDs against owner-visible resources. Reject shared credentials, implicit datapack defaults and public sharing. Verify positive restricted reads as well as raw denial.
2. Owner provisions one dedicated AMP database inside campaign-ops-dp. Check compute budget first. For external access create the writer with ingress_external and a narrow egress IP allowlist. Record the reported address, login and initial password securely. Verify TLS and endpoint identity for every role DSN against the provisioned writer. Reject unregistered hosts, mismatched database names, disabled certificate verification and non-AMP targets. Never provision on normal startup.
3. Run role and schema setup per TDD §1. Test an isolated scenario before loading evaluation data. Resolve capability failures on Meko before enabling execution. Owner secrets and administrative DSN belong only to privileged workers. Use an explicit deployment manifest with allowed datapack IDs, database ID, writer host and port, model ID, schema revision and quota budget. Store the sanitized manifest as an ops artifact. Pin its hash in deployment configuration.
4. Startup verifies manifest digest, MCP schemas, identity separation, AMP grants and required tools. Gate POST /runs on all ten deployment checks. Allow authenticated bootstrap diagnostics before readiness. Report unavailable dependencies with 503 and disable controls. Never synthesize a success result.

## AMP routing

Apply [registry.sql](../db/registry.sql) once after roles.sql and before the scenario migration. The privileged bootstrap worker registers each scenario tuple after successful migration and access checks. Derive schema names from its validated key per TDD §1. Create qh_control.runs and the scenario campaign_runs record in one transaction. Check owner_subject against the authenticated operator before resolving any request, including SSE and replay. Bind lesson actions to the supplied run. Use the same service to route all scoped SQL. Scope pending operation keys by run and keep the Meko conversation ID on campaign_runs.

## Required operations by stage

| Stage | Required Meko input and operation | Completion evidence |
| --- | --- | --- |
| Ingest | Owner uploads brand sources via knowledgebase_upload_document and completes the returned upload flow. Store raw synthetic tickets and sealed split via artifact_put in raw only. Seed AMP from verified artifacts. | Searchable versioned brand sentinel, private manifest digest and verified 450/50 split |
| Start | Create AMP run and owner conversation_create in ops with run metadata. Publish cohort and prompt versions via artifact_put. | AMP links conversation, seed, config, parent and remote artifact keys |
| Plan | Each bidder fetches its authorized cohort and prompt via artifact_get. Query brand via knowledgebase_search. Retrieve the exact versioned rules artifact for typed checks. | Record document IDs and hashes, validated proposal or abstention, conversation_add_message and track_token_usage per model call |
| Handoff | Owner validates and uploads canonical proposals. Restricted reader verifies each authorized artifact against AMP registry and trace. | Record remote content hash and local SHA-256 separately. Reject unlisted or mismatched content |
| Arbitrate | Load verified proposal and rule artifacts, join AMP customer context and rolling spend, apply TDD rules. | AMP records per-customer decisions. Publish a sanitized plan artifact and trace before unlocking dispatch |
| Dispatch | Confirm the Meko plan and active rule versions before entering the time-critical section. Use AMP for final guard, policy state, spend and simulated sink. | Atomic AMP dispatch or audited block, then redacted batch artifact and trace receipt |
| Analyze | Read treatment_analysis on AMP. Bind a hashed aggregate evidence artifact to the analyst conversation and usage record. | Candidate, SQL hash and private support lineage in AMP |
| Review | Persist signed-in operator action in AMP. On approval owner calls memory_add and memory_promote under the same writer identity. Search via restricted knowledgebase_search and verify the exact rule digest. | Activation requires successful retrieval plus current AMP eligibility. Rejections remain in AMP and a sanitized review trace |
| Cycle 2 | Clone the AMP parent history logically. ON requires matching promoted knowledge, source lineage and active_lessons. OFF uses the same Meko resources with lesson retrieval disabled. | Separate conversation and artifact namespaces for each run, same paired draws and brand snapshot |
| Compare | ADR-27 baseline uses isolated AMP rows and Meko artifacts with synthetic canaries. Measure both arms from AMP and recorded usage. | Publish seed reports, aggregate confidence intervals and sensitivity_report.json to ops via artifact_put |
| Revoke and forget | AMP transaction removes eligibility and invalidates affected links. Recheck active set on each read. Owner publishes only a redacted receipt. | Show denied retrieval on next run and audit status. Never put personal fields in searchable records |
| Inspect and resume | Fetch conversation_get as its owning identity, artifact_get by verified keys, and AMP checkpoints. | Read-only historical display with actual provenance. Missing dependencies disable inspection |

## Consistency and failure handling

AMP is authoritative for the business transaction. MCP operations are separate network calls. Write a pending operation in run_events within the transaction with a unique operation key derived from run ID, stage, entity and input digest. Serialize claims per key. Store only redacted inputs or references. Record remote acknowledgements, then complete the stage. On restart reconstruct progress from AMP and Meko, never from worker disk. Retry reads with bounded backoff. Reconcile uncertain writes by recorded IDs and content or trace lookup. Pause for operator reconciliation if ambiguous, especially promotion and token reporting. Never blindly repeat a dispatch or usage event.

A platform outage blocks new work. Preserve already-committed sends and resume pending audit publication before the next stage. Do not delay protective revocation when AMP is available but MCP is down. Mark synchronization pending and keep affected reads blocked. An unavailable AMP means no dispatch or successful deletion acknowledgement. The 800 ms deadline covers the final AMP guard. No model or remote MCP call belongs inside that transaction.

Use run-specific conversation IDs and explicit datapack IDs. Agent IDs are attribution metadata. Never rely on them for authorization. Persist redacted action summaries and digests only, excluding private reasoning, raw prompts, customer IDs, canary contents and secret keys. Restrict general context_search to probes. Filter knowledge by approved document ID, run lineage, scope and hash before exposing any text. Automatic extraction cannot authorize a rule. Keep artifacts below 1 MB per chunk with an ordered hash manifest for larger outputs.

Preflight quotas using discovered entitlements and projected calls across seeds, sweeps and variants. Batch by cohort and record actual consumption. Stop at quota exhaustion and resume only after capacity is available. Never silently reduce the 20-seed requirement or substitute estimates for usage receipts.

## Release test

Run a live synthetic seed end to end, interrupt after a committed dispatch and restart with empty worker storage. Prove no duplicate send, successful trace reconstruction, denied raw access, OFF isolation and immediate exclusion of a revoked lesson. Disconnect MCP and AMP separately in integration tests. Require blocked progression and prove that a local file or alternate database cannot restore readiness. Save redacted evidence in Meko. A full report additionally requires every planned seed and recorded human review.
