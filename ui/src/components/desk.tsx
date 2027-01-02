"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { UserButton } from "@clerk/nextjs";
import {
  AlertCircle,
  ArrowRight,
  Bell,
  BookOpen,
  Check,
  ClipboardList,
  Copy,
  Download,
  FileText,
  HelpCircle,
  History,
  Home,
  Layers,
  Moon,
  RefreshCw,
  Search,
  Sliders,
  Sparkles,
  Sun,
  UploadCloud,
  Users,
  X,
} from "lucide-react";
import { Wordmark } from "./site-nav";
import { QuietAI } from "./quiet-ai";
import { TeamPanel } from "./team-panel";
import { RichDataTable, type ColumnDef } from "./data-table";
import { usePrefs } from "./prefs-provider";
import { roles } from "@/lib/roles";
import { POLICY_TEMPLATES } from "@/lib/practice-data";
import { formatDate, formatNumber, makeErrorRef } from "@/lib/format";

type Role = (typeof roles)[number];
type Row = { account: string; [k: string]: string };
type Plan = { stage: string; message: string; channel: string; variant: number };
type Policy = { cap: number; channels: string[]; passage: string; blocked: string[] };
type Arm = { wins: number; n: number; variant: number; interval: number[] | null };
type Data = {
  revision: number;
  snapshot?: string;
  rows: Row[];
  policy?: Policy;
  status: string;
  plan: Record<string, Plan>;
  brief: { lesson_effect?: string; priority?: string; objective?: string; channel?: string };
  conversation: string;
  evidence: Record<string, { arms: Arm[]; winner: number | null; status: string }>;
  lessons: Record<string, number>;
  trace: { agent: string; choice?: string|number; prompt_hash?:string; input?: string; lesson?: string; stage?: string }[];
  audit: { actor: string; role_name: string; scope: string; at: string; action: string }[];
};

const channels: Record<string, string> = { email: "Email", in_app_badge: "In-app", sms_push: "SMS / push" };
const labels: Record<string, string> = {
  account: "Account ID",
  ticket: "Ticket severity",
  owner: "Ownership",
  stage: "Lifecycle stage",
  contacts: "Contacts · 7d",
  preferred: "Preferred channel",
  decision: "Contact status",
  consent: "Marketing consent",
  none: "No open ticket",
  yes: "Yes",
  no: "No",
  ...channels,
};

function fmt(s: string) {
  return labels[s] || s.replaceAll("_", " ").replace(/^./, (v) => v.toUpperCase());
}

const tabIcons = [Layers, Users, BookOpen, History];
const SAMPLE_PASSAGE = "Never invent discounts or SLA numbers.";

const intros: Record<string, string> = {
  "Campaign plan": "Review one recommendation per eligible account before handing the plan to your team.",
  Audience: "See which accounts are eligible and why others are on hold.",
  Lessons: "Compare observed copy outcomes before applying a variant to the next campaign.",
  "Decision trail": "Follow each agent’s contribution to the current plan.",
  "Contact policy": "Set the rules that every campaign must follow.",
  "CRM import": "Bring in a current, pseudonymous snapshot from your CRM.",
  "Contact activity": "Review each account’s seven-day contact count and preferred channel.",
  "Support holds": "Keep promotional messages on hold while your team resolves P1 and P2 tickets.",
  "Account protection": "Keep sales and partner relationships out of automated outreach.",
  "Consent requests": "Review consent, record an opt-out or remove a workspace account.",
  "Access log": "See the most recent 100 CRM workspace reads and changes by authenticated operator.",
  "All accounts": "Find an account by its CRM reference and update its outreach restrictions.",
};

const initialPolicy: Policy = { cap: 2, channels: ["email", "in_app_badge"], blocked: [], passage: "" };

function PolicyForm({ saved, busy, readOnly, submit }: { saved?: Policy; busy: boolean; readOnly: boolean; submit: (p: Policy) => void }) {
  const [p, set] = useState(saved || initialPolicy);
  const [words, edit] = useState(p.blocked.join(", "));
  const [dirty, setDirty] = useState(false);

  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  function applyPreset(preset: Policy) {
    set({ ...preset });
    edit(preset.blocked.join(", "));
    setDirty(true);
  }

  return (
    <form
      className="policyGrid settings"
      onSubmit={(e) => {
        e.preventDefault();
        if (readOnly) return;
        setDirty(false);
        submit({ ...p, passage: p.passage.trim(), blocked: words.split(",").map((s) => s.trim()).filter(Boolean) });
      }}
    >
      <section className="panel policyMain"><div className="sectionTitle">
        <h3>Contact limits</h3>
        <span className="tag good">{saved ? "Configured" : "New policy"}</span>
      </div>

      <div className="chipRow" aria-label="Policy templates">
        <small><b>Quick presets:</b></small>
        {POLICY_TEMPLATES.map((tpl) => (
          <button key={tpl.id} aria-pressed={p.cap===tpl.policy.cap && p.passage===tpl.policy.passage && p.channels.join()===tpl.policy.channels.join()} type="button" className="chipBtn" disabled={busy || readOnly} onClick={() => applyPreset(tpl.policy)}>
            {tpl.name}
          </button>
        ))}
      </div>

      <label>
        Maximum contacts per account in seven days *
        <input
          type="number"
          inputMode="numeric"
          required
          min={1}
          max={10}
          disabled={readOnly}
          value={p.cap || ""}
          onChange={(e) => { set({ ...p, cap: +e.target.value }); setDirty(true); }}
        />
        <small className="qh-help">Recommended default: 2 messages per 7 days.</small>
      </label>

      <fieldset>
        <legend>Enabled channels *</legend>
        <div className="choices">
          {Object.entries(channels).map(([cid, label]) => (
            <label key={cid}>
              <input
                type="checkbox"
                disabled={readOnly}
                checked={p.channels.includes(cid)}
                onChange={(e) => {
                  set({ ...p, channels: e.target.checked ? [...p.channels, cid] : p.channels.filter((x) => x !== cid) });
                  setDirty(true);
                }}
              />
              {label}
            </label>
          ))}
        </div>
      </fieldset>
      {!p.channels.length && <small role="alert" className="qh-field-err">Select at least one channel to save this policy.</small>}

      <h3>Brand rules</h3>
      <label>
        Approved passage from the Meko brand knowledge base *
        <textarea
          required
          minLength={8}
          maxLength={300}
          disabled={readOnly}
          placeholder="Paste the exact approved wording (8–300 characters)"
          value={p.passage}
          onChange={(e) => { set({ ...p, passage: e.target.value }); setDirty(true); }}
        />
      </label>
      <div className="chipRow">
        <button type="button" className="chipBtn" disabled={readOnly} onClick={() => { set({ ...p, passage: SAMPLE_PASSAGE }); setDirty(true); }}>
          Use sample passage
        </button>
        <a href="/sample/brand" className="quietLink" download>
          <Download size={14} /> Sample brand.md
        </a>
        <small>{p.passage.length}/300 chars</small>
      </div>
      <small>Planning checks for an exact match in your indexed Meko brand playbook before drafting.</small>

      <label>
        Blocked phrases (optional, comma-separated)
        <input
          disabled={readOnly}
          value={words}
          onChange={(e) => { edit(e.target.value); setDirty(true); }}
          placeholder="Last chance, hurry, exclusive"
        />
      </label>

      </section>
      <aside className="policyPreview">
        <h3>Your policy</h3>
        <dl aria-live="polite">
          <div><dt>Limit</dt><dd>{p.cap || "—"} per 7 days</dd></div>
          <div><dt>Channels</dt><dd>{p.channels.map(c=>channels[c as keyof typeof channels]).join(", ") || "None"}</dd></div>
          <div><dt>Brand rules</dt><dd>{p.passage.trim().length>=8?"Ready for review":"Passage needed"}</dd></div>
          <div><dt>Blocked phrases</dt><dd>{words.split(",").filter(w=>w.trim()).length}</dd></div>
        </dl>
        <p>Changes apply to your next plan. You’ll review them before they take effect.</p>
      <div className="chipRow">
        <button disabled={busy || readOnly || !p.channels.length || p.passage.trim().length < 8} className="pill">
          Save policy <Check size={16} />
        </button>
        {dirty && <small>Unsaved changes</small>}
      </div>
      </aside>
    </form>
  );
}

function Importer({ results, busy, readOnly, approvedIds, submit }: { results?: boolean; busy: boolean; readOnly: boolean; approvedIds?: string[]; submit: (s: string) => void }) {
  const [csv, set] = useState("");
  const [error, fail] = useState("");
  const [loadingSample, setLoadingSample] = useState(false);

  async function loadSample() {
    setLoadingSample(true);
    fail("");
    try {
      const r = await fetch("/sample/contacts");
      if (!r.ok) throw Error("Could not load sample CSV.");
      set(await r.text());
    } catch (e) {
      fail(e instanceof Error ? e.message : "Could not load sample CSV.");
    } finally {
      setLoadingSample(false);
    }
  }

  function downloadResultsTemplate() {
    if (!approvedIds?.length) return;
    const body = ["account,converted", ...approvedIds.map((aid) => aid + ",")].join("\r\n");
    const a = document.createElement("a");
    a.download = "outcomes-template.csv";
    a.href = URL.createObjectURL(new Blob([body], { type: "text/csv" }));
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  const lines = csv.trim() ? csv.trim().split(/\r?\n/) : [];
  return (
    <section className="panel settings">
      <h3>{results ? "Record observed conversions" : "Import accounts"}</h3>
      <p>
        {results
          ? "Include every approved account exactly once. Use account,converted with yes or no. Only upload outcomes for the plan actually used."
          : "Use account IDs only. Do not include names, addresses or ticket text. Import updates matching accounts and keeps existing holds and opt-outs."}
      </p>
      <div className="chipRow">
        {!results ? (
          <>
            <a href="/sample/contacts" className="quietLink" download>
              <Download size={16} /> Download sample CSV
            </a>
            <button type="button" className="chipBtn" disabled={loadingSample || busy || readOnly} onClick={() => void loadSample()}>
              {loadingSample ? "Loading…" : "Load sample CSV (8 accounts)"}
            </button>
          </>
        ) : approvedIds?.length ? (
          <button type="button" className="chipBtn" onClick={downloadResultsTemplate}>
            <Download size={14} /> Download blank outcomes template ({approvedIds.length})
          </button>
        ) : null}
      </div>
      <label className="upload">
        <UploadCloud />
        <span>Select CSV file (max 500 KB)</span>
        <input
          type="file"
          disabled={readOnly}
          accept=".csv,text/csv"
          onChange={async (e) => {
            const f = e.target.files?.[0];
            if (!f) return;
            set("");
            fail("");
            if (f.size > 500000) return fail("Choose a file smaller than 500 KB.");
            try { set(await f.text()); } catch { fail("Cannot read this file."); }
          }}
        />
      </label>
      {lines.length > 0 && (
        <>
          <small>{Math.max(0, lines.length - 1)} data lines · First 3 lines preview</small>
          <pre>{lines.slice(0, 3).join("\n")}</pre>
        </>
      )}
      {error && <p role="alert" className="qh-field-err">{error}</p>}
      <button disabled={!csv || busy || readOnly} className="pill" onClick={() => submit(csv)}>
        {results ? "Analyze outcomes" : "Import accounts"} <ArrowRight size={16} />
      </button>
    </section>
  );
}

type DeskProps = {
  role: Role;
  startTab: number;
  name: string;
  workspaceId: string;
  isOwner: boolean;
  clerk: boolean;
  warning: string;
  grantedRoles: string[];
  switchRole: (roleId: string) => void;
  workspaces: { workspace_id: string; is_owner: boolean }[];
  changeWorkspace: (id: string) => void;
};

export function Desk({ role, startTab, name, switchRole, workspaceId, isOwner, grantedRoles, clerk, warning, workspaces, changeWorkspace }: DeskProps) {
  const { prefs, updatePrefs, unreadCount, setSearchOpen, openHelp, setSettingsOpen, setNotifsOpen, pushToast, addNotification, setExtraRecords, online } = usePrefs();
  const areas = roles.filter((r) => grantedRoles.includes(r.id));
  const canManage = grantedRoles.includes("operations");
  const [tab, select] = useState(startTab);
  const [showTeam, setShowTeam] = useState(false);
  const [data, set] = useState<Data>();
  const [busy, wait] = useState(false);
  const [busyAction, setBusyAction] = useState("");
  const [elapsed, setElapsed] = useState(0);
  const [error, fail] = useState("");
  const [errorRef, setErrorRef] = useState("");
  const [notice, say] = useState("");
  const [selectedRow, setSelectedRow] = useState<Row | null>(null);
  const [confirm, ask] = useState<{ label: string; action: string; payload: object; detail: string }>();
  const cancelPollRef = useRef(false);
  const retry = useRef({ body: "", key: "" });

  const title = showTeam ? "Team & invites" : role.tabs[tab];
  const id = role.id;
  const wsQs = workspaceId ? "&workspace_id=" + encodeURIComponent(workspaceId) : "";
  const wsOnlyQs = workspaceId ? "?workspace_id=" + encodeURIComponent(workspaceId) : "";
  const go = (n: number) => { setShowTeam(false); select(n); say(""); fail(""); };

  useEffect(() => {
    if (!busy) { setElapsed(0); return; }
    const started = Date.now();
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [busy]);

  // Register live workspace rows in Global Search (Ctrl+K)
  useEffect(() => {
    if (!data?.rows) return;
    setExtraRecords(
      data.rows.slice(0, 30).map((r) => ({
        id: r.account,
        label: r.account,
        detail: `${role.tool} · ${r.decision || r.ticket || r.owner || r.consent || ""}`,
        onSelect: () => setSelectedRow(r),
      }))
    );
  }, [data?.rows, role.tool, setExtraRecords]);

  async function sync(action = "", payload: object = {}) {
    if (busy) return;
    if (action && prefs.readOnly) {
      pushToast({ title: "Read-only viewing mode is enabled", body: "Turn it off in Settings to save changes.", severity: "warning" });
      return;
    }
    wait(true);
    cancelPollRef.current = false;
    setBusyAction(action || "load");
    fail("");
    setErrorRef("");
    say("");
    try {
      const body = JSON.stringify({ action, role: id, revision: data?.revision, ...payload });
      if (action && retry.current.body !== body) retry.current = { body, key: crypto.randomUUID() };
      const useAsyncJob = action === "plan" || action === "accept" || action === "results";
      let result: any;
      if (useAsyncJob) {
        const startRes = await fetch("/api/proxy/workspace/jobs" + wsOnlyQs, {
          method: "POST",
          headers: { "Content-Type": "application/json", "Idempotency-Key": retry.current.key },
          body,
        });
        const startData = await startRes.json();
        if (!startRes.ok) throw Error(typeof startData.detail === "string" ? startData.detail : "Could not start multi-agent job.");
        if (startRes.status === 202 && startData.job_id) {
          const deadline = Date.now() + 15 * 60_000;
          let job: any = startData;
          let resumeAt = Date.now() + 120_000;
          const jobKey = retry.current.key;
          while (job.status === "queued" || job.status === "running") {
            if (cancelPollRef.current) {
              pushToast({ title: "Stopped waiting on screen", body: "The background job continues on the server. Click Refresh shortly.", severity: "info" });
              return;
            }
            if (Date.now() > deadline) throw Error("Multi-agent run is still processing. Refresh the workspace shortly.");
            await new Promise((res) => setTimeout(res, 2500));
            const pollRes = await fetch(`/api/proxy/workspace/jobs/${encodeURIComponent(startData.job_id)}${wsOnlyQs}`, { cache: "no-store" });
            if ([502,503,504].includes(pollRes.status)) continue;
            job = await pollRes.json();
            if (pollRes.ok && ["queued","running"].includes(job.status) && Date.now() >= resumeAt) {
              resumeAt = Date.now() + 120_000;
              const wake = await fetch("/api/proxy/workspace/jobs" + wsOnlyQs, {
                method:"POST",headers:{"Content-Type":"application/json","Idempotency-Key":jobKey},body,
              });
              if (!wake.ok && wake.status < 500) throw Error("Check your access and refresh the workspace.");
            }
            if (!pollRes.ok) throw Error(typeof job.detail === "string" ? job.detail : "Unable to check job status.");
          }
          if (job.status === "failed") {
            retry.current = { body: "", key: "" };
            throw Error(typeof job.error === "string" ? job.error : "Multi-agent job failed.");
          }
          result = job.result;
          addNotification({ title: `${fmt(action)} finished`, body: `Revision ${result.revision} is ready to review.`, severity: "success", kind: "jobs", href: "/tool" });
        } else {
          result = startData;
        }
      } else {
        const r = await fetch(
          "/api/proxy/workspace" + (action ? wsOnlyQs : "?role=" + id + wsQs),
          action ? { method: "POST", headers: { "Content-Type": "application/json", "Idempotency-Key": retry.current.key }, body } : { cache: "no-store" }
        );
        result = await r.json();
        if (!r.ok) {
          if (r.status === 401) throw Error("Your session expired. Sign in again — any typed form draft stays in your browser.");
          throw Error(typeof result.detail === "string" ? result.detail : "Check your inputs and try again.");
        }
      }
      set(result);
      retry.current = { body: "", key: "" };
      if (action === "export") download(result);
      if (action) {
        const msg =
          action === "export" ? "Reviewed CSV prepared. Recheck holds in your CRM before using it." :
          action === "approve" ? "Plan approved. No messages have been sent." :
          action === "plan" ? "Draft plan created with Meko Cloud." :
          action === "policy" ? "Contact policy saved." :
          action === "import" ? "CRM snapshot imported." :
          action === "accept" ? "Lesson approved in Meko." :
          action === "results" ? "Results recorded. Review the evidence in Lessons." :
          "Workspace updated.";
        say(msg);
        // Offer instant Undo on reversible hold/protection actions.
        const reverseMap: Record<string, string> = { hold: "resolve", resolve: "hold", protect: "release", release: "protect" };
        const revAct = reverseMap[action];
        const acc = (payload as { account?: string }).account;
        pushToast({
          title: msg,
          severity: "success",
          undoLabel: revAct && acc ? `Undo (${fmt(revAct)})` : undefined,
          onUndo: revAct && acc ? () => void sync(revAct, { account: acc }) : undefined,
        });
        return msg;
      }
    } catch (e) {
      if (!action) set(undefined);
      const ref = makeErrorRef();
      setErrorRef(ref);
      const msg = e instanceof Error ? e.message : "Unable to connect to the workspace.";
      fail(msg);
      pushToast({ title: msg, severity: "error", errorRef: ref, onRetry: () => void sync(action, payload) });
    } finally {
      wait(false);
      setBusyAction("");
    }
  }

  useEffect(() => {
    void sync();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function request(label: string, action: string, payload: object = {}, detail = "This updates the shared workspace. Any current plan and its pending reviews will be cleared.") {
    ask({ label, action, payload, detail });
  }

  function rowAction(r: Row) {
    const tuple =
      id === "support" ? (["P1", "P2"].includes(r.ticket) ? ["Resolve ticket", "resolve"] : ["Place P1 hold", "hold"]) :
      id === "sales" ? (r.owner === "direct" ? ["Protect account", "protect"] : ["Release account", "release"]) :
      null;
    return (
      <div className="rowActions">
        {tuple ? (
          <button disabled={busy || prefs.readOnly} onClick={() => request(tuple[0] + " · " + r.account, tuple[1], { account: r.account })}>
            {tuple[0]}
          </button>
        ) : id === "privacy" ? (
          <>
            {r.consent === "yes" && (
              <button disabled={busy || prefs.readOnly} onClick={() => request("Opt out · " + r.account, "optout", { account: r.account })}>
                Opt out
              </button>
            )}
            <button
              disabled={busy || prefs.readOnly}
              className="danger"
              onClick={() =>
                request(
                  "Delete " + r.account,
                  "delete",
                  { account: r.account },
                  "Permanently remove this CRM account from Quiet Hours and block reimport. This clears the current plan and all workspace lessons. You must handle deletion in the source CRM separately."
                )
              }
            >
              Delete
            </button>
          </>
        ) : null}
      </div>
    );
  }

  const accounts = data?.rows || [];
  const eligible = accounts.filter((c) => c.decision === "Eligible").length;
  const restricted = accounts.filter((c) => (id === "support" ? ["P1", "P2"].includes(c.ticket) : id === "sales" ? c.owner !== "direct" : c.consent === "no"));
  const base = tab === 0 && (id === "support" || id === "sales") ? restricted : accounts;
  const col = id === "support" ? "ticket" : id === "sales" ? "owner" : id === "privacy" ? "consent" : "decision";
  const plan = Object.entries(data?.plan || {});
  const needsPolicy = Boolean(data && !data.policy && (id === "lifecycle" || id === "operations"));
  const needsImport = Boolean(data && data.status !== "measured" && (!data.rows.length || !data.snapshot || Date.parse(data.snapshot) <= Date.now() - 86400000) && (id === "lifecycle" || id === "operations"));
  const setupDoneCount = (data?.policy ? 1 : 0) + (!needsImport ? 1 : 0) + (plan.length > 0 ? 1 : 0);
  const setupPct = Math.round((setupDoneCount / 3) * 100);

  function download(fresh: Data) {
    if (fresh.status !== "approved") return;
    const rows = Object.entries(fresh.plan);
    const body = ["account,stage,channel,variant,message", ...rows.map(([account, r]) => [account, r.stage, r.channel, r.variant, '"' + r.message.replaceAll('"', '""') + '"'].join(","))].join("\r\n");
    const a = document.createElement("a");
    a.download = "reviewed-plan-" + fresh.revision + ".csv";
    a.href = URL.createObjectURL(new Blob(["\uFEFF" + body], { type: "text/csv;charset=utf-8" }));
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  const tableColumns: ColumnDef<Row>[] = base.length
    ? Object.keys(base[0]).map((key) => ({
        key,
        label: fmt(key),
        numeric: key === "contacts",
        render: (val) =>
          key === col ? (
            <span className={"tag " + (["yes", "Eligible", "none", "resolved", "direct"].includes(String(val)) ? "good" : "")}>
              {fmt(String(val))}
            </span>
          ) : (
            fmt(String(val ?? "Not provided"))
          ),
      }))
    : [{ key: "account", label: "Account ID" }];

  const statusText =
    busyAction === "plan" ? `Running specialist agents with Meko Cloud… (${elapsed}s elapsed — typical plan takes 1–3 min)` :
    busyAction === "accept" ? `Promoting approved lesson to Meko Cloud… (${elapsed}s elapsed)` :
    `Working with Meko Cloud…${elapsed >= 2 ? ` (${elapsed}s)` : ""}`;

  const isDark = prefs.theme === "dark";

  return (
    <div className="workspace workroom">
      <aside className="rail">
        <div className="deskIdentity"><Wordmark />        <div className="profile">
          {clerk ? <UserButton /> : <div className="avatar">{Array.from(name)[0].toUpperCase()}</div>}
          {(
            <div>
              <b>{name}</b>
              <small>{clerk ? (isOwner ? "Workspace owner" : "Team member") : "Local operator"}</small>
            </div>
          )}
        </div>

        {workspaces.length > 1 && (
          <select className="workspacePicker" aria-label="Active workspace" value={workspaceId} disabled={busy} onChange={(e) => changeWorkspace(e.target.value)}>
            {workspaces.map((w) => (
              <option key={w.workspace_id} value={w.workspace_id}>
                {w.is_owner ? "My workspace" : "Shared workspace"} · {w.workspace_id.slice(-6)}
              </option>
            ))}
          </select>
        )}

</div>
        <div className="dock" aria-label="Workspace navigation">
        <Link className="dockHome" href="/" title="Quiet Hours home"><Home size={18}/><span>Quiet Hours</span></Link>
        {areas.length > 1 && (
          <div className="railRoles" role="group" aria-label="Workspace tools">

            {areas.map((r) => (
              <button
                key={r.id}
                type="button"
                disabled={busy && !!busyAction && busyAction !== "load"}
                aria-pressed={!showTeam && r.id === id}
                title={r.tool} aria-label={r.tool}
                className={"railRoleBtn" + (!showTeam && r.id === id ? " active" : "")}
                onClick={() => (r.id === id ? go(0) : switchRole(r.id))}
              >
                <r.icon size={16} />
                <span>{r.tool}</span>
              </button>
            ))}
          </div>
        )}

        <div className="dockLinks"><Link href="/practice" aria-label="Practice mode" title="Practice mode"><Sparkles size={18}/></Link><Link href="/docs" title="Field guide" aria-label="Field guide"><FileText size={18}/></Link></div>
            {data && !showTeam && <QuietAI key={workspaceId+id} role={id} query={wsOnlyQs} rows={data.rows}
              revision={data.revision} locked={busy||prefs.readOnly} run={sync}
              progress={busy?("Working on "+(busyAction||"request")+" · "+elapsed+"s"):error}
              />}
        </div>
        <nav aria-label="Current tools" className={id==="operations"&&!showTeam?"policyNav":""}>
          {role.tabs.map((t, i) => {
            const Icon = i === 0 ? role.icon : tabIcons[i];
            return (
              <button className="toolTab" data-sequence={i+1} data-caption={id==="operations"?[data?.policy?"Policy saved":"Set limits and brand rules",data?.snapshot?"Snapshot imported":"Add your accounts","Review contact history"][i]:undefined} onClick={() => go(i)} aria-current={!showTeam && tab === i ? "page" : undefined} key={t}>
                <Icon size={18} />
                {t}
              </button>
            );
          })}
          {clerk && isOwner && (
            <button onClick={() => { setShowTeam(true); say(""); fail(""); }} aria-current={showTeam ? "page" : undefined}>
              <Users size={18} />
              Team &amp; invites
            </button>
          )}
        </nav>

      </aside>

      <section className="deskBody">
        <div className="topline">
          <span>
            <Link href="/" className="quietLink" style={{ display: "inline" }}>Home</Link> / {showTeam ? "Workspace" : role.tool} / <b>{title}</b>
          </span>
          <div className="chipRow" style={{ margin: 0 }}>
            <span className={"qh-conn-pill " + (online ? "ok" : "warn")} role="status">
              <span className="qh-dot" /> {online ? "Connected" : "Offline"}
            </span>
            {prefs.readOnly && <span className="tag">Read-only</span>}
            <button type="button" className="iconBtn" aria-label="Global search (Ctrl+K)" title="Search (Ctrl+K)" onClick={() => setSearchOpen(true)}><Search size={14} /></button>
            <button type="button" className="iconBtn" aria-label="Notifications" title="Notifications" onClick={() => setNotifsOpen(true)} style={{ position: "relative" }}>
              <Bell size={14} />
              {unreadCount > 0 && <span className="qh-badge-dot">{unreadCount}</span>}
            </button>
            <button type="button" className="iconBtn" aria-label="Open help" title="Help (?)" onClick={() => openHelp("page")}><HelpCircle size={14} /></button>
            <button type="button" className="iconBtn" aria-label="Open settings" title="Settings" onClick={() => setSettingsOpen(true)}><Sliders size={14} /></button>
            <button type="button" className="iconBtn" aria-label="Toggle theme" onClick={() => updatePrefs({ theme: isDark ? "light" : "dark" })}>
              {isDark ? <Sun size={14} /> : <Moon size={14} />}
            </button>
            <button className="iconBtn" title="Refresh workspace" aria-label="Refresh workspace" disabled={busy} onClick={() => void sync()}>
              <RefreshCw className={busy ? "animate-spin" : ""} size={14} />
            </button>
          </div>
        </div>

        <div className="deskInner doc-fade-in" key={title}>
          {showTeam ? (
            <TeamPanel workspaceId={workspaceId} />
          ) : (
            <>
              <div className="kicker">{tab === 0 ? "WELCOME, " + name.toUpperCase() : role.tool.toUpperCase()}</div>
              <h1>{title}</h1>
              <p>{intros[title]}</p>
              {warning && <p className="setupNote" role="status">{warning}</p>}
              {error && (
                <div className="errorBox" role="alert">
                  <AlertCircle />
                  <div>
                    <b>Couldn’t complete this request</b>
                    <p>{error}</p>
                    {errorRef && <small>Reference code: <code>{errorRef}</code></small>}
                    <div className="chipRow">
                      <button type="button" onClick={() => void sync()}>Refresh workspace</button>
                      {errorRef && (
                        <button type="button" className="chipBtn" onClick={() => void navigator.clipboard?.writeText(`Ref: ${errorRef}\n${error}`)}>
                          <Copy size={12} /> Copy error report
                        </button>
                      )}
                      <Link href="/docs">Setup guide</Link>
                    </div>
                  </div>
                </div>
              )}

              {busy && (
                <div role="status" className="qh-job-banner">
                  <div className="sectionTitle" style={{ marginBottom: 6 }}>
                    <b>{statusText}</b>
                    {(busyAction === "plan" || busyAction === "accept" || busyAction === "results") && (
                      <button type="button" className="chipBtn" onClick={() => { cancelPollRef.current = true; }}>
                        Stop waiting
                      </button>
                    )}
                  </div>
                  <div className="qh-progress-track">
                    <span style={{ width: `${Math.min(95, Math.max(12, elapsed * 1.2))}%` }} />
                  </div>
                </div>
              )}

              {notice && <p role="status" className="notice">{notice}</p>}

              {error && !data && (
                <div className="setupNote">
                  <b>{title} · Getting connected</b>
                  <p>
                    {id === "operations" ? "Connect the AMP workspace to import your CRM snapshot. You can review the required columns first." :
                     id === "lifecycle" ? "Planning requires a current CRM snapshot and a brand policy from marketing operations." :
                     id === "privacy" ? "This view requires privacy access. It shows consent status and access records without message text." :
                     id === "support" ? "Connect the support workspace to place or resolve P1 and P2 holds." :
                     "Connect the sales workspace to review account ownership and release holds."}
                  </p>
                  <div className="chipRow">
                    {id === "operations" ? <a href="/sample/contacts" download>Download CSV template</a> : <Link href="/evidence">View the published example report</Link>}
                    <Link href="/practice">Try Practice mode while offline</Link>
                  </div>
                </div>
              )}

              {data && (
                <>
                  <div className={"stats"+(title==="Contact policy"?" compactStats":"")}>
                    {[
                      [formatNumber(accounts.length, prefs.numberLocale), "Accounts"],
                      ...(id === "lifecycle" || id === "operations"
                        ? [[formatNumber(eligible, prefs.numberLocale), "Eligible"], [formatNumber(accounts.length - eligible, prefs.numberLocale), data.policy ? "On hold" : "Awaiting policy"]]
                        : [[formatNumber(restricted.length, prefs.numberLocale), id === "privacy" ? "Opted out" : id === "support" ? "On hold" : "Protected"], [formatNumber(accounts.length - restricted.length, prefs.numberLocale), id === "privacy" ? "Opted in" : id === "support" ? "No critical ticket" : "Direct"]]),
                    ].map(([n, label]) => (
                      <div key={String(label)}>
                        <small>{label}</small>
                        <b>{n}</b>
                      </div>
                    ))}
                  </div>

                  {title!=="Contact policy" && (needsPolicy || needsImport) && (
                    <div className="onboardingRail" role="region" aria-label="Workspace setup checklist">
                      <div style={{ flex: 1, minWidth: 220 }}>
                        <b>Quick setup checklist ({setupPct}%)</b>
                        <div className="qh-progress-track" style={{ marginTop: 6 }}>
                          <span style={{ width: setupPct + "%" }} />
                        </div>
                        <div className="onboardingSteps" style={{ marginTop: 6 }}>
                          <span className={data.policy ? "done" : ""}>{data.policy ? "✓" : "1."} Contact policy</span>
                          <span className={!needsImport ? "done" : ""}>{!needsImport ? "✓" : "2."} CRM CSV snapshot</span>
                          <span className={plan.length > 0 ? "done" : ""}>{plan.length > 0 ? "✓" : "3."} Build campaign plan</span>
                        </div>
                      </div>
                      {id === "lifecycle" && canManage && (
                        <button type="button" className="chipBtn" onClick={() => switchRole("operations")}>
                          Open policy &amp; imports <ArrowRight size={14} />
                        </button>
                      )}
                      {id === "operations" && (
                        <div className="chipRow" style={{ margin: 0 }}>
                          {needsPolicy && <button type="button" className="chipBtn" onClick={() => go(0)}>Go to Contact policy</button>}
                          {needsImport && <button type="button" className="chipBtn" onClick={() => go(1)}>Go to CRM import</button>}
                        </div>
                      )}
                    </div>
                  )}

                  {id === "operations" && eligible > 0 && grantedRoles.includes("lifecycle") && (
                    <div className="onboardingRail">
                      <b>{eligible} eligible accounts</b>
                      <button type="button" className="chipBtn" disabled={busy} onClick={() => switchRole("lifecycle")}>
                        Open campaign plan <ArrowRight size={14} />
                      </button>
                    </div>
                  )}

                  {title === "Contact policy" ? (
                    <PolicyForm key={data.revision} saved={data.policy} busy={busy} readOnly={prefs.readOnly} submit={(policy) => request("Save contact policy", "policy", { policy })} />
                  ) : title === "CRM import" ? (
                    <Importer key={data.revision} busy={busy} readOnly={prefs.readOnly} submit={(csv) => request("Import account snapshot", "import", { csv })} />
                  ) : title === "Campaign plan" ? (
                    <>
                      <section className="panel">
                        <div className="sectionTitle">
                          <h3>Outreach review</h3>
                          <span className="tag good">{fmt(data.status)}</span>
                        </div>
                        {!plan.length ? (
                          <div className="empty">
                            <ClipboardList />
                            <h3>{eligible ? "Ready to plan" : "No eligible accounts yet"}</h3>
                            <p>{eligible ? "Create a draft using shared brand context and approved lessons." : canManage ? "Check your contact policy, imported accounts and holds." : "Ask the workspace owner to check contact policy, imports and holds."}</p>
                            <div className="inlineActions">
                              <button className="pill" disabled={busy || !eligible || prefs.readOnly} title={!eligible ? "Import eligible accounts first" : undefined} onClick={() => void sync("plan")}>
                                Build campaign plan <ArrowRight size={16} />
                              </button>
                              {!eligible && !needsPolicy && !needsImport && canManage && (
                                <button type="button" className="secondary" onClick={() => switchRole("operations")}>
                                  Open policy &amp; imports
                                </button>
                              )}
                            </div>
                          </div>
                        ) : (
                          <>
                            {data.brief.lesson_effect&&<p className="setupNote"><b>How memory changed this plan</b> {data.brief.lesson_effect}</p>}
                            <p>{fmt(data.brief.objective || "")} · Review {fmt(data.brief.priority || "")} first · Lead channel {fmt(data.brief.channel || "")}</p>
                            <RichDataTable
                              scopeKey="plan"
                              title="Campaign plan"
                              rows={plan.map(([account, r]) => ({ account, stage: r.stage, channel: r.channel, message: r.message }))}
                              rowId={(r) => r.account}
                              columns={[
                                { key: "account", label: "Account" },
                                { key: "stage", label: "Segment", render: (v) => fmt(String(v)) },
                                { key: "channel", label: "Channel", render: (v) => fmt(String(v)) },
                                { key: "message", label: "Personalized template" },
                              ]}
                              filterField="stage"
                              filterLabel="segment"
                              formatFilterValue={fmt}
                            />
                            <div className="inlineActions" style={{ marginTop: 18 }}>
                              {data.status === "draft" && (
                                <button className="pill" disabled={busy || prefs.readOnly} onClick={() => request("Approve plan", "approve", {}, "Mark this plan ready for export. No messages will be sent.")}>
                                  Approve plan <Check size={16} />
                                </button>
                              )}
                              {data.status === "approved" && (
                                <button className="pill" disabled={busy || !!error} onClick={() => void sync("export")}>
                                  Export reviewed CSV <Download size={16} />
                                </button>
                              )}
                              {data.status === "measured" && (
                                <>
                                  <button className="pill" disabled={busy} onClick={() => go(2)}>Review lessons</button>
                                  <small>After review, import fresh contact counts before planning again.</small>
                                </>
                              )}
                              <button className="rowLink" disabled={busy || prefs.readOnly} onClick={() => request("Withdraw plan", "withdraw")}>
                                Withdraw plan
                              </button>
                            </div>
                          </>
                        )}
                      </section>
                      {data.status === "approved" && (
                        <Importer results approvedIds={plan.map(([key]) => key)} busy={busy} readOnly={prefs.readOnly} submit={(csv) => request("Analyze observed results", "results", { csv }, "These will be recorded as the outcomes of the approved plan.")} />
                      )}
                    </>
                  ) : title === "Lessons" ? (
                    <section className="panel">
                      <h3>Copy performance</h3>
                      <p>Observed rates with 95% Wilson intervals. A review requires at least 30 outcomes per variant and non-overlapping intervals. These are associations, not proof of lift.</p>
                      {!Object.keys(data.evidence).length && <div className="empty"><BookOpen />No outcomes recorded for this plan.</div>}
                      {Object.entries(data.evidence).map(([stage, e]) => (
                        <article className="lesson" key={stage}>
                          <div className="sectionTitle">
                            <b>{fmt(stage)}</b>
                            <span className="tag">{fmt(e.status)}</span>
                          </div>
                          {e.arms.map((a) => (
                            <p key={a.variant}>
                              Variant {a.variant + 1} · {a.wins}/{a.n} converted {a.interval && "(" + a.interval.map((v) => (v * 100).toFixed(1) + "%").join(" – ") + ")"}
                              <small>{plan.find(([, p]) => p.stage === stage && p.variant === a.variant)?.[1].message}</small>
                            </p>
                          ))}
                          {e.status === "pending" && (
                            <div className="inlineActions">
                              <button className="pill" disabled={busy || prefs.readOnly} onClick={() => request("Approve lesson", "accept", { stage }, "Promote this copy preference to Meko for future plans.")}>
                                Approve variant {(e.winner ?? 0) + 1}
                              </button>
                              <button className="secondary" disabled={busy || prefs.readOnly} onClick={() => void sync("reject", { stage })}>
                                Reject
                              </button>
                            </div>
                          )}
                        </article>
                      ))}
                      <h3>Active lessons</h3>
                      {Object.entries(data.lessons).map(([stage, w]) => (
                        <div className="sectionTitle" key={stage}>
                          {fmt(stage)} · Variant {w + 1}
                          <button disabled={busy || prefs.readOnly} className="rowLink" onClick={() => request("Withdraw lesson", "withdraw", { stage })}>Withdraw</button>
                        </div>
                      ))}
                      {!Object.keys(data.lessons).length && <p>No active lessons.</p>}
                    </section>
                  ) : title === "Decision trail" ? (
                    <section className="panel">
                      <h3>Agent decisions</h3>
                      <small>{data.conversation || "Create a plan to start a trace."}</small>
                      {!data.trace.length ? (
                        <div className="empty">
                          <History />
                          <h3>No agent decisions yet</h3>
                          <p>Build a campaign plan to record Meko artifacts and each agent’s choice.</p>
                          <button type="button" className="secondary" onClick={() => go(0)}>Go to Campaign plan</button>
                        </div>
                      ) : (
                        data.trace.map((t, i) => (
                          <div className="lesson" key={i}>
                            <b>{fmt(t.agent)} · {t.agent==="copy"&&t.choice!=null&&["0","1"].includes(String(t.choice))?
                              (t.lesson?"Approved ":"")+"variant "+(Number(t.choice)+1)+(t.stage?" for "+fmt(t.stage):""):t.choice ?? "Observed results"}</b>
                            {t.prompt_hash&&<small>Prompt SHA-256 {t.prompt_hash}</small>}
                            <small>Meko artifact · {t.input || t.lesson}</small>
                          </div>
                        ))
                      )}
                    </section>
                  ) : title === "Access log" ? (
                    <section className="panel">
                      <h3>Workspace activity</h3>
                      <RichDataTable
                        scopeKey="audit"
                        title="Access log"
                        rows={data.audit.map((a, i) => ({
                          id: String(i),
                          at: formatDate(a.at, prefs.dateFormat, prefs.timeZone, true),
                          actor: a.actor,
                          role_name: a.role_name,
                          action: fmt(a.action),
                          scope: a.scope,
                        }))}
                        rowId={(r) => r.id}
                        columns={[
                          { key: "at", label: "Time" },
                          { key: "actor", label: "Operator" },
                          { key: "role_name", label: "Role" },
                          { key: "action", label: "Action" },
                          { key: "scope", label: "Visible fields" },
                        ]}
                        filterField="role_name"
                        filterLabel="role"
                      />
                    </section>
                  ) : (
                    <section className="panel">
                      <RichDataTable
                        scopeKey={`${id}-${tab}`}
                        title={title}
                        rows={base}
                        rowId={(r) => r.account}
                        columns={tableColumns}
                        filterField={col}
                        filterLabel={fmt(col)}
                        formatFilterValue={fmt}
                        hiddenNote="Click any account row to open details in a side panel."
                        onRowClick={(r) => setSelectedRow(r)}
                        rowActions={!["lifecycle", "operations"].includes(id) ? rowAction : undefined}
                        sensitiveExportWarning="This export contains only pseudonymous Account IDs — double-check permissions before sharing outside your workspace."
                      />
                    </section>
                  )}

                  <small className="reference">
                    {data.snapshot && "CRM snapshot · " + formatDate(data.snapshot, prefs.dateFormat, prefs.timeZone, true) + " · "}
                    Meko AMP · Revision {data.revision} · Planning only · No outbound delivery
                  </small>
                </>
              )}
            </>
          )}
        </div>
      </section>

      {/* Account Side Panel */}
      {selectedRow && (
        <div className="qh-drawer-backdrop" role="dialog" aria-modal="true" aria-label={`Details for ${selectedRow.account}`} onClick={(e) => { if (e.target === e.currentTarget) setSelectedRow(null); }}>
          <aside className="qh-drawer doc-fade-in">
            <header className="qh-drawer-head">
              <div>
                <span className="kicker">ACCOUNT DETAILS</span>
                <h2>{selectedRow.account}</h2>
              </div>
              <button type="button" className="iconBtn" aria-label="Close details" onClick={() => setSelectedRow(null)}><X size={16} /></button>
            </header>
            <div className="qh-drawer-body qh-stack">
              <div className="qh-info-card">
                <dl className="qh-dl">
                  {Object.entries(selectedRow).map(([k, v]) => (
                    <div key={k}><dt>{fmt(k)}</dt><dd>{fmt(String(v ?? "Not provided"))}</dd></div>
                  ))}
                </dl>
                {!["lifecycle", "operations"].includes(id) && (
                  <div style={{ marginTop: 14 }}>{rowAction(selectedRow)}</div>
                )}
              </div>
              {data?.plan?.[selectedRow.account] && (
                <div className="qh-info-card">
                  <h3>Related campaign draft</h3>
                  <p><b>{fmt(data.plan[selectedRow.account].channel)}</b> · {fmt(data.plan[selectedRow.account].stage)}</p>
                  <p>{data.plan[selectedRow.account].message}</p>
                </div>
              )}
            </div>
          </aside>
        </div>
      )}

      {confirm && (
        <dialog className="confirmation" ref={(node) => { if (node && !node.open) node.showModal(); }} onCancel={() => ask(undefined)}>
          <div className="sectionTitle">
            <h3>{confirm.label}</h3>
            <button aria-label="Cancel" onClick={() => ask(undefined)}><X size={18} /></button>
          </div>
          <p>{confirm.detail}</p>
          <div className="inlineActions">
            <button className="secondary" autoFocus onClick={() => ask(undefined)}>Cancel</button>
            <button className="pill" onClick={() => { ask(undefined); void sync(confirm.action, confirm.payload); }}>Confirm</button>
          </div>
        </dialog>
      )}
    </div>
  );
}
