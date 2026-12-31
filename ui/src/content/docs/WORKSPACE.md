# Quiet Hours workspace guide

Quiet Hours helps one organization review customer contact decisions. The CRM workspace at /tool uses imported account references, seven-day activity and observed results. The experiment lab at /lab uses synthetic customers. Neither sends customer messages.

## Connect a workspace

1. Start with a dedicated, verified Meko deployment following [the Meko contract](MEKO.md). For an existing deployment, apply [workspace.sql](../db/workspace.sql) once as the AMP bootstrap admin after the control registry exists. New deployments apply it during registry bootstrap. Keep admin secrets off the web server. Do not reset or reseed historical schemas.
2. Set QH_WORKSPACE_ROLES in the backend environment to the smallest comma-separated set needed by the authenticated operator. Available values are lifecycle, operations, support, sales and privacy. Empty grants deny all CRM access. All users of one local proxy share its operator identity and grants. Keep the service on loopback. Use separately authenticated operator instances with distinct QH_OWNER_SUBJECT and QH_OPERATOR_TOKEN for separate people. A shared public deployment requires a trusted identity gateway and per-user authorization. Onboarding sets the display name and preferred view for one browser tab only.
3. Supply distinct Meko identities through MEKO_RESEARCH_KEY, MEKO_SEGMENTATION_KEY, MEKO_COPY_KEY, MEKO_CHANNEL_KEY and MEKO_ANALYTICS_KEY. Allow the required ops artifact reads and deny raw access. Research needs brand knowledge search, copy needs promoted ops search. Keep ownership and promotion privileges on the backend only. Confirm each credential's actual account and datapack grants in Meko. Different token strings alone cannot establish separate accounts. For new lab runs, supply the additional bidder and analyst keys in [.env.example](../.env.example). The original restricted identity is retained for infrastructure checks and the arbiter.
4. Keep the same private HMAC secret across operator instances sharing a tenant. Rotate previously exposed credentials before using real data and plan a migration for existing tombstones if changing the HMAC secret.
5. Set QH_OPERATOR_TOKEN in ui/.env.local to match the backend. Use QH_ALLOWED_ORIGIN=http://localhost:3000 on both sides. Run `uv run uvicorn src.api.main:app --host 127.0.0.1 --port 8000` from the repository and `npm.cmd --prefix ui run start` after `npm.cmd --prefix ui run build`. Open http://localhost:3000/tool. The static homepage and historical report are available without a cloud connection.

## Run a campaign review

- Marketing operations sets the seven-day contact cap, enabled channels and blocked phrases. Copy an exact approved excerpt from the indexed brand playbook into the policy. For the sample brand, try “Never invent discounts or SLA numbers.” Exact spelling and capitalization matter.
- Import a CSV with the columns in [contacts.csv](../data/synthetic/contacts.csv). Use opaque IDs, never names, addresses or ticket text. Supply the exact lifecycle stage, preferred channel and number of prior contacts over seven days. One snapshot can contain up to 2,000 rows and 500 KB. Only accounts in the latest import are eligible. Earlier opt-outs, serious tickets and protected ownership survive a refresh. The snapshot expires after 24 hours. The CRM remains authoritative for activity.
- Support can open or resolve a critical hold. Sales can protect or release an account. Privacy can opt out or delete an account. These changes invalidate the plan. Deletion removes the AMP workspace profile, prevents reimport with the same reference and clears all linked lesson eligibility conservatively. Aggregate Meko artifacts, promoted memory, audit receipts, source CRM data, previous exports and backups have separate retention boundaries.
- Lifecycle builds a draft. Research verifies the brand passage and proposes an objective. Segmentation orders supplied lifecycle groups. Channel planning chooses review priority within the enabled channels. Each account retains its preferred channel. Copy selects a lead from eligible templates and the service balances two variants within each group when possible. Approved lessons select one variant on later plans. Model inputs contain aggregate counts and templates. Customer references and contact details stay out of model inputs.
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

For the read-only browser check, stop any existing local servers. In one PowerShell window start the API against the completed role namespace, using its 32 hexadecimal characters. In another, build and start the UI with the matching server-side token and origin. Run the last command in a third window with Chrome installed.

```powershell
$env:CRM_TEST_ID = "<namespace>"
uv run python -c "import os,uuid,uvicorn; from src.api.main import create_app; uvicorn.run(create_app(workspace_test_id=uuid.UUID(os.environ['CRM_TEST_ID']).hex),host='127.0.0.1',port=8000)"

npm.cmd --prefix ui run build
npm.cmd --prefix ui run start

uv run --with playwright python tests/e2e/workspace_browser.py
```

The browser check expects 87 synthetic accounts. It visits all role tabs at desktop and mobile widths. The proxy shares one operator, so use the restricted FastAPI checks above for authorization. Read [the audit](BUILD_AUDIT.md) for the distinction between workflow verification and empirical results.
