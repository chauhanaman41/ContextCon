"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  Archive,
  ArrowRight,
  BarChart3,
  Check,
  CheckCircle2,
  Copy,
  Download,
  History,
  Lock,
  Plus,
  Redo2,
  RotateCcw,
  Sparkles,
  Trash2,
  Undo2,
  Unlock,
  UploadCloud,
  X,
} from "lucide-react";
import { RichDataTable, type ColumnDef } from "./data-table";
import { usePrefs } from "./prefs-provider";
import {
  POLICY_TEMPLATES,
  SAMPLE_MESSAGE_TEMPLATES,
  SAMPLE_PRACTICE_ACCOUNTS,
  practiceEligibility,
  type PracticeAccount,
  type PracticePolicy,
} from "@/lib/practice-data";
import {
  exportJsonBackup,
  exportRowsCsv,
  formatCurrency,
  formatDate,
  formatNumber,
  parseFlexibleDate,
} from "@/lib/format";

type PracticeSnapshot = {
  accounts: PracticeAccount[];
  trash: (PracticeAccount & { deletedAt: string })[];
  policy: PracticePolicy;
  imports: { id: string; at: string; added: number; skipped: number; snapshot: PracticeAccount[] }[];
};

const STORAGE_KEY = "qh-practice-sandbox-v1";
const DRAFT_KEY = "qh-practice-draft-v1";

function initialSnapshot(blank: boolean): PracticeSnapshot {
  return {
    accounts: blank ? [] : SAMPLE_PRACTICE_ACCOUNTS.map((a) => ({ ...a, versions: [] })),
    trash: [],
    policy: { ...POLICY_TEMPLATES[0].policy },
    imports: [],
  };
}

export function PracticeSandbox({ startBlank = false }: { startBlank?: boolean }) {
  const { prefs, updatePrefs, pushToast, openHelp, setExtraRecords } = usePrefs();
  const [state, setState] = useState<PracticeSnapshot>(() => initialSnapshot(startBlank));
  const [past, setPast] = useState<PracticeSnapshot[]>([]);
  const [future, setFuture] = useState<PracticeSnapshot[]>([]);
  const [tab, setTab] = useState<"accounts" | "dashboard" | "import" | "trash">("accounts");
  const [chartMode, setChartMode] = useState<"chart" | "table">("chart");
  const [selected, setSelected] = useState<PracticeAccount | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [statusFilterJump, setStatusFilterJump] = useState<string>("");
  const [confirmDelete, setConfirmDelete] = useState<PracticeAccount | null>(null);
  const [guided, setGuided] = useState({ created: false, searched: false, edited: false });

  // Form state (single-column, inline validation, review before submit, autosave draft)
  const [form, setForm] = useState({
    account: "",
    stage: "activation" as PracticeAccount["stage"],
    preferred: "email" as PracticeAccount["preferred"],
    contacts: "0",
    consent: "yes" as "yes" | "no",
    ticket: "none" as PracticeAccount["ticket"],
    owner: "direct" as PracticeAccount["owner"],
    targetDate: "2027-01-10",
    estimatedValue: "15000",
    notes: "",
  });
  const [showOptional, setShowOptional] = useState(false);
  const [formErrors, setFormErrors] = useState<Record<string, string>>({});
  const [formWarnings, setFormWarnings] = useState<string[]>([]);
  const [dirty, setDirty] = useState(false);
  const [reviewStep, setReviewStep] = useState(false);
  const firstErrRef = useRef<HTMLInputElement>(null);

  // Import wizard state
  const [rawImport, setRawImport] = useState("");
  const [mapping, setMapping] = useState<Record<string, number>>({});
  const [dupMode, setDupMode] = useState<"skip" | "update">("skip");
  const [dryRunResult, setDryRunResult] = useState<{ ok: PracticeAccount[]; errors: { line: number; raw: string; reason: string }[] } | null>(null);

  useEffect(() => {
    if (startBlank) return;
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) setState(JSON.parse(saved));
      const draft = localStorage.getItem(DRAFT_KEY);
      if (draft) {
        setForm(JSON.parse(draft));
      }
    } catch {
      // Ignore corrupt browser storage cleanly.
    }
  }, [startBlank]);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch {}
  }, [state]);

  useEffect(() => {
    if (!dirty || !prefs.autoBackup) return;
    try {
      localStorage.setItem(DRAFT_KEY, JSON.stringify(form));
    } catch {}
  }, [form, dirty, prefs.autoBackup]);

  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => {
      if (dirty) { e.preventDefault(); e.returnValue = ""; }
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  // Register practice records in Global Search (Ctrl+K)
  useEffect(() => {
    setExtraRecords(
      state.accounts.filter((a) => !a.archived).slice(0, 20).map((a) => ({
        id: a.account,
        label: a.account,
        detail: `${a.stage.replace("_", " ")} · ${practiceEligibility(a, state.policy)}`,
        onSelect: () => { setSelected(a); setTab("accounts"); },
      }))
    );
  }, [state.accounts, state.policy, setExtraRecords]);

  function commit(next: PracticeSnapshot, toastMsg?: string) {
    setPast((p) => [...p.slice(-19), state]);
    setFuture([]);
    setState(next);
    if (toastMsg) {
      pushToast({
        title: toastMsg,
        severity: "success",
        undoLabel: "Undo",
        onUndo: () => undo(),
      });
    }
  }

  function undo() {
    setPast((p) => {
      if (!p.length) return p;
      const prev = p[p.length - 1];
      setFuture((f) => [state, ...f]);
      setState(prev);
      pushToast({ title: "Undid last practice change", severity: "info" });
      return p.slice(0, -1);
    });
  }

  function redo() {
    setFuture((f) => {
      if (!f.length) return f;
      const next = f[0];
      setPast((p) => [...p, state]);
      setState(next);
      pushToast({ title: "Redid practice change", severity: "info" });
      return f.slice(1);
    });
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null;
      if (el && ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName)) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && !e.shiftKey) {
        e.preventDefault(); undo();
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && e.shiftKey) {
        e.preventDefault(); redo();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  function validateForm() {
    const errs: Record<string, string> = {};
    const warns: string[] = [];
    const idClean = form.account.trim().toUpperCase();
    if (!idClean) errs.account = "Enter an Account ID (for example AC-00109).";
    else if (/@/.test(idClean)) errs.account = "Use a pseudonymous Account ID, never an email address.";
    else if (idClean.length > 24) errs.account = "Account ID must be 24 characters or fewer.";
    else if (!editingId && state.accounts.some((a) => a.account.toUpperCase() === idClean)) {
      warns.push(`Likely duplicate: ${idClean} already exists. Click it in the table to edit instead.`);
    }
    const cNum = Number(form.contacts);
    if (Number.isNaN(cNum) || cNum < 0 || cNum > 50) errs.contacts = "Enter a number between 0 and 50.";
    else if (cNum >= 10) warns.push("Unusual count: 10+ contacts in 7 days is very high.");
    if (form.targetDate.trim()) {
      const parsed = parseFlexibleDate(form.targetDate);
      if (!parsed.ok) errs.targetDate = parsed.error;
    }
    const valNum = Number(form.estimatedValue || "0");
    if (form.estimatedValue && (Number.isNaN(valNum) || valNum < 0)) errs.estimatedValue = "Enter a positive amount or leave blank.";
    else if (valNum > 500000) warns.push(`Unusual amount (${formatCurrency(valNum, prefs.currency, prefs.numberLocale)}) — double-check before saving.`);
    setFormErrors(errs);
    setFormWarnings(warns);
    if (Object.keys(errs).length > 0) {
      setTimeout(() => firstErrRef.current?.focus(), 20);
      return false;
    }
    return true;
  }

  function openNewForm(prefillId = "") {
    if (prefs.readOnly) {
      pushToast({ title: "Read-only mode is on", body: "Turn it off in Settings to add or edit records.", severity: "warning" });
      return;
    }
    setEditingId(null);
    setReviewStep(false);
    setFormErrors({});
    setFormWarnings([]);
    setForm({
      account: prefillId || `AC-00${110 + state.accounts.length}`,
      stage: "activation",
      preferred: "email",
      contacts: "0",
      consent: "yes",
      ticket: "none",
      owner: "direct",
      targetDate: "2027-01-10",
      estimatedValue: "15000",
      notes: "",
    });
    setDirty(false);
    setShowForm(true);
  }

  function openEditForm(acc: PracticeAccount) {
    if (acc.locked) {
      pushToast({ title: `${acc.account} is locked`, body: "Unlock this record in its side panel before editing.", severity: "warning" });
      return;
    }
    setEditingId(acc.account);
    setReviewStep(false);
    setFormErrors({});
    setFormWarnings([]);
    setForm({
      account: acc.account,
      stage: acc.stage,
      preferred: acc.preferred,
      contacts: String(acc.contacts),
      consent: acc.consent,
      ticket: acc.ticket,
      owner: acc.owner,
      targetDate: acc.targetDate || "",
      estimatedValue: acc.estimatedValue ? String(acc.estimatedValue) : "",
      notes: acc.notes || "",
    });
    setShowOptional(true);
    setDirty(false);
    setShowForm(true);
  }

  function saveForm(addAnother = false) {
    if (!validateForm()) return;
    const now = new Date().toISOString();
    const cleanId = form.account.trim().toUpperCase();
    const dateParsed = form.targetDate.trim() ? parseFlexibleDate(form.targetDate) : null;
    const nextRec: PracticeAccount = {
      account: cleanId,
      stage: form.stage,
      preferred: form.preferred,
      contacts: Number(form.contacts),
      consent: form.consent,
      ticket: form.ticket,
      owner: form.owner,
      targetDate: dateParsed && dateParsed.ok ? dateParsed.iso : undefined,
      estimatedValue: form.estimatedValue ? Number(form.estimatedValue) : undefined,
      notes: form.notes.trim() || undefined,
      updatedAt: now,
      updatedBy: "You (Practice mode)",
      versions: [],
    };
    if (editingId) {
      const existing = state.accounts.find((a) => a.account === editingId);
      if (existing) {
        const snap = { stage: existing.stage, preferred: existing.preferred, contacts: existing.contacts, consent: existing.consent, ticket: existing.ticket, owner: existing.owner };
        nextRec.versions = [{ at: now, by: "You", snapshot: snap, note: "Before edit" }, ...existing.versions].slice(0, 10);
      }
      commit(
        { ...state, accounts: state.accounts.map((a) => (a.account === editingId ? nextRec : a)) },
        `Updated ${cleanId}`
      );
      setGuided((g) => ({ ...g, edited: true }));
    } else {
      commit({ ...state, accounts: [nextRec, ...state.accounts] }, `Added ${cleanId}`);
      setGuided((g) => ({ ...g, created: true }));
    }
    setDirty(false);
    setReviewStep(false);
    try { localStorage.removeItem(DRAFT_KEY); } catch {}
    if (addAnother) openNewForm();
    else setShowForm(false);
  }

  function duplicateRecord(a: PracticeAccount) {
    const newId = `${a.account}-COPY`;
    const copy: PracticeAccount = { ...a, account: newId, locked: false, updatedAt: new Date().toISOString(), updatedBy: "You (duplicate)", versions: [] };
    commit({ ...state, accounts: [copy, ...state.accounts] }, `Duplicated ${a.account} → ${newId}`);
  }

  function deleteToTrash(a: PracticeAccount) {
    if (a.locked) {
      pushToast({ title: `${a.account} is locked`, body: "Unlock before deleting.", severity: "warning" });
      return;
    }
    commit(
      {
        ...state,
        accounts: state.accounts.filter((x) => x.account !== a.account),
        trash: [{ ...a, deletedAt: new Date().toISOString() }, ...state.trash],
      },
      `Moved ${a.account} to Recycle bin`
    );
    setSelected(null);
    setConfirmDelete(null);
  }

  function restoreFromTrash(a: PracticeAccount) {
    const { deletedAt: _, ...rest } = a as PracticeAccount & { deletedAt: string };
    commit(
      { ...state, accounts: [rest, ...state.accounts], trash: state.trash.filter((x) => x.account !== a.account) },
      `Restored ${a.account}`
    );
  }

  function toggleLock(a: PracticeAccount) {
    const updated = { ...a, locked: !a.locked };
    commit(
      { ...state, accounts: state.accounts.map((x) => (x.account === a.account ? updated : x)) },
      updated.locked ? `Locked ${a.account}` : `Unlocked ${a.account}`
    );
    setSelected(updated);
  }

  function toggleArchive(a: PracticeAccount) {
    const updated = { ...a, archived: !a.archived };
    commit(
      { ...state, accounts: state.accounts.map((x) => (x.account === a.account ? updated : x)) },
      updated.archived ? `Archived ${a.account}` : `Unarchived ${a.account}`
    );
    setSelected(updated);
  }

  function restoreVersion(a: PracticeAccount, versionIdx: number) {
    const v = a.versions[versionIdx];
    if (!v) return;
    const restored: PracticeAccount = {
      ...a,
      ...(v.snapshot as Partial<PracticeAccount>),
      updatedAt: new Date().toISOString(),
      updatedBy: "You (version restore)",
    };
    commit(
      { ...state, accounts: state.accounts.map((x) => (x.account === a.account ? restored : x)) },
      `Restored ${a.account} to earlier version`
    );
    setSelected(restored);
  }

  // Import wizard parsing & dry-run
  const parsedLines = useMemo(() => {
    const clean = rawImport.replace(/^\uFEFF/, "").trim();
    if (!clean) return { headers: [] as string[], rows: [] as string[][] };
    const lines = clean.split(/\r?\n/).filter((l) => l.trim());
    const headers = lines[0].split(",").map((s) => s.trim());
    const rows = lines.slice(1).map((l) => l.split(",").map((s) => s.trim()));
    return { headers, rows };
  }, [rawImport]);

  useEffect(() => {
    if (!parsedLines.headers.length) return;
    const auto: Record<string, number> = {};
    const fields = ["account", "stage", "preferred", "contacts", "consent", "ticket", "owner"];
    for (const f of fields) {
      const idx = parsedLines.headers.findIndex((h) => h.toLowerCase().includes(f));
      if (idx >= 0) auto[f] = idx;
    }
    setMapping(auto);
  }, [parsedLines.headers]);

  function runDryImport() {
    const ok: PracticeAccount[] = [];
    const errors: { line: number; raw: string; reason: string }[] = [];
    parsedLines.rows.forEach((cols, i) => {
      const id = (cols[mapping.account ?? 0] || "").trim();
      if (!id) { errors.push({ line: i + 2, raw: cols.join(","), reason: "Missing Account ID" }); return; }
      if (/@/.test(id)) { errors.push({ line: i + 2, raw: cols.join(","), reason: "Contains email address — use Account IDs only" }); return; }
      const contacts = Number(cols[mapping.contacts ?? 3] ?? 0);
      if (Number.isNaN(contacts) || contacts < 0) { errors.push({ line: i + 2, raw: cols.join(","), reason: "Invalid weekly contact count" }); return; }
      ok.push({
        account: id.toUpperCase(),
        stage: (["activation", "reengagement", "post_resolution"].includes(cols[mapping.stage ?? 1]) ? cols[mapping.stage ?? 1] : "activation") as PracticeAccount["stage"],
        preferred: (["email", "in_app_badge", "sms_push"].includes(cols[mapping.preferred ?? 2]) ? cols[mapping.preferred ?? 2] : "email") as PracticeAccount["preferred"],
        contacts,
        consent: cols[mapping.consent ?? 4] === "no" ? "no" : "yes",
        ticket: (["none", "P1", "P2", "resolved"].includes(cols[mapping.ticket ?? 5]) ? cols[mapping.ticket ?? 5] : "none") as PracticeAccount["ticket"],
        owner: (["direct", "sales", "partner"].includes(cols[mapping.owner ?? 6]) ? cols[mapping.owner ?? 6] : "direct") as PracticeAccount["owner"],
        updatedAt: new Date().toISOString(),
        updatedBy: "CSV import (practice)",
        versions: [],
      });
    });
    setDryRunResult({ ok, errors });
  }

  function applyDryImport() {
    if (!dryRunResult || !dryRunResult.ok.length) return;
    const prevSnapshot = state.accounts;
    const map = new Map(state.accounts.map((a) => [a.account, a]));
    let added = 0, skipped = 0;
    for (const r of dryRunResult.ok) {
      if (map.has(r.account)) {
        if (dupMode === "update") map.set(r.account, r);
        else skipped++;
      } else {
        map.set(r.account, r);
        added++;
      }
    }
    commit(
      {
        ...state,
        accounts: Array.from(map.values()),
        imports: [{ id: crypto.randomUUID(), at: new Date().toISOString(), added, skipped, snapshot: prevSnapshot }, ...state.imports].slice(0, 10),
      },
      `Imported ${added} account(s) (${skipped} skipped)`
    );
    setDryRunResult(null);
    setRawImport("");
    setTab("accounts");
  }

  // Metrics & charts
  const activeAccounts = state.accounts.filter((a) => !a.archived);
  const statusCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const a of activeAccounts) {
      const s = practiceEligibility(a, state.policy);
      counts[s] = (counts[s] || 0) + 1;
    }
    return counts;
  }, [activeAccounts, state.policy]);

  const enrichedRows = useMemo(
    () =>
      state.accounts.map((a) => ({
        ...a,
        eligibility: practiceEligibility(a, state.policy),
      })),
    [state.accounts, state.policy]
  );

  const columns: ColumnDef<typeof enrichedRows[number]>[] = [
    { key: "account", label: prefs.terms.account + " ID" },
    { key: "eligibility", label: "Contact status", render: (v) => <span className={"tag" + (v === "Eligible" ? " good" : "")}>{String(v)}</span> },
    { key: "stage", label: "Stage", render: (v) => String(v).replaceAll("_", " ") },
    { key: "preferred", label: "Channel", render: (v) => String(v).replaceAll("_", " ") },
    { key: "contacts", label: "Contacts (7d)", numeric: true, render: (v) => `${v} msgs` },
    { key: "consent", label: "Opted in", render: (v) => (v === "yes" ? "Yes" : "No") },
    { key: "ticket", label: "Ticket", render: (v) => (v === "none" ? "None" : String(v)) },
    { key: "owner", label: "Owner", defaultVisible: false },
    { key: "estimatedValue", label: `Est. value (${prefs.currency})`, numeric: true, defaultVisible: false, render: (v) => (v ? formatCurrency(Number(v), prefs.currency, prefs.numberLocale) : "Not provided") },
    { key: "updatedAt", label: "Last updated", defaultVisible: false, render: (v) => formatDate(String(v), prefs.dateFormat, prefs.timeZone) },
  ];

  const guidedPct = Math.round(([guided.created, guided.searched, guided.edited].filter(Boolean).length / 3) * 100);

  return (
    <div className="wrap chapter product doc-fade-in">
      {/* Honest Practice Mode banner */}
      <div className="statusBanner warn" role="region" aria-label="Practice mode notice">
        <div className="sectionTitle" style={{ marginBottom: 0 }}>
          <div>
            <b><Sparkles size={15} style={{ display: "inline", marginRight: 6 }} /> Practice mode — saves nothing real</b>
            <small>Try every control safely in your browser. Zero records are written to AMP and zero emails are sent.</small>
          </div>
          <div className="chipRow" style={{ margin: 0 }}>
            <Link href="/tool" className="pill">Open live workspace <ArrowRight size={14} /></Link>
            <button type="button" className="chipBtn" onClick={() => openHelp("page")}>Need help?</button>
          </div>
        </div>
      </div>

      {/* Header */}
      <header className="sectionTitle" style={{ marginTop: 24, flexWrap: "wrap" }}>
        <div>
          <span className="kicker">INTERACTIVE SANDBOX · LOCAL ONLY</span>
          <h1 style={{ fontSize: "clamp(32px,4vw,52px)", margin: "10px 0 6px" }}>Try Quiet Hours</h1>
          <p style={{ margin: 0 }}>Explore sample {prefs.terms.account.toLowerCase()}s, templates, imports, undo/redo, charts and exports.</p>
        </div>
        <div className="chipRow">
          <button type="button" className="chipBtn" disabled={!past.length} onClick={undo} title={!past.length ? "Nothing to undo yet" : "Undo (Ctrl+Z)"}>
            <Undo2 size={14} /> Undo
          </button>
          <button type="button" className="chipBtn" disabled={!future.length} onClick={redo} title={!future.length ? "Nothing to redo yet" : "Redo (Ctrl+Shift+Z)"}>
            <Redo2 size={14} /> Redo
          </button>
          <button type="button" className="chipBtn" onClick={() => {
            const at = new Date().toISOString();
            exportJsonBackup({ exportedAt: at, ...state }, `quiet-hours-practice-backup-${at.slice(0, 10)}.json`);
            updatePrefs({ lastBackupAt: at });
            pushToast({ title: "Practice backup downloaded", severity: "success" });
          }}>
            <Download size={14} /> Backup JSON
          </button>
          <button type="button" className="pill" onClick={() => openNewForm()}>
            <Plus size={15} /> Add {prefs.terms.account.toLowerCase()}
          </button>
        </div>
      </header>

      {/* Getting started progress bar */}
      <section className="onboardingRail" aria-label="Practice checklist" style={{ marginBottom: 18 }}>
        <div style={{ flex: 1, minWidth: 220 }}>
          <b>Guided practice ({guidedPct}%)</b>
          <div className="qh-progress-track" style={{ marginTop: 8 }}>
            <span style={{ width: guidedPct + "%" }} />
          </div>
          <div className="onboardingSteps" style={{ marginTop: 8 }}>
            <span className={guided.created ? "done" : ""}>{guided.created ? "✓" : "1."} Create a record</span>
            <span className={guided.searched ? "done" : ""}>{guided.searched ? "✓" : "2."} Filter or search</span>
            <span className={guided.edited ? "done" : ""}>{guided.edited ? "✓" : "3."} Edit a record</span>
          </div>
        </div>
        <div className="chipRow" style={{ margin: 0 }}>
          <button type="button" className="chipBtn" onClick={() => commit(initialSnapshot(false), "Loaded 8 sample accounts")}>
            Load sample data
          </button>
          <button type="button" className="chipBtn" onClick={() => commit(initialSnapshot(true), "Removed sample data — starting blank")}>
            Remove sample data
          </button>
        </div>
      </section>

      {/* Policy template presets */}
      <div className="chipRow" aria-label="Policy templates" style={{ marginBottom: 16 }}>
        <small style={{ marginRight: 4 }}><b>Active policy preset:</b></small>
        {POLICY_TEMPLATES.map((tpl) => {
          const active = state.policy.cap === tpl.policy.cap && state.policy.passage === tpl.policy.passage;
          return (
            <button
              key={tpl.id}
              type="button"
              className={"chipBtn" + (active ? " selected" : "")}
              onClick={() => commit({ ...state, policy: { ...tpl.policy } }, `Switched to “${tpl.name}”`)}
            >
              {active && <Check size={12} />} {tpl.name}
            </button>
          );
        })}
      </div>

      {/* Tabs */}
      <div className="qh-tab-bar" role="tablist" aria-label="Practice sections">
        {[
          { id: "accounts", label: `${prefs.terms.account}s (${state.accounts.length})` },
          { id: "dashboard", label: "Dashboard & charts" },
          { id: "import", label: "Import wizard" },
          { id: "trash", label: `Recycle bin (${state.trash.length})` },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={tab === t.id}
            className={"chipBtn" + (tab === t.id ? " selected" : "")}
            onClick={() => setTab(t.id as typeof tab)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* KPI cards (click any number to filter!) */}
      <div className="stats" style={{ marginBottom: 20 }}>
        {[
          { label: "Total active", val: activeAccounts.length, def: "Non-archived accounts in practice mode", jump: "" },
          { label: "Eligible now", val: statusCounts["Eligible"] || 0, def: "Below limit, opted in, no urgent ticket", jump: "Eligible" },
          { label: "Support hold", val: statusCounts["Support hold"] || 0, def: "Paused due to open P1 or P2 ticket", jump: "Support hold" },
          { label: "Opted out", val: statusCounts["Opted out"] || 0, def: "Declined marketing contact", jump: "Opted out" },
        ].map((k) => (
          <button
            key={k.label}
            type="button"
            className="qh-kpi-btn"
            title={k.def}
            onClick={() => { setStatusFilterJump(k.jump); setTab("accounts"); setGuided((g) => ({ ...g, searched: true })); }}
          >
            <small>{k.label}</small>
            <b>{formatNumber(k.val, prefs.numberLocale)}</b>
            <span className="qh-kpi-def">{k.def}</span>
          </button>
        ))}
      </div>

      {/* Tab content */}
      {tab === "accounts" && (
        <section className="panel">
          <RichDataTable
            scopeKey={"practice-" + statusFilterJump}
            title={prefs.terms.account + "s"}
            rows={enrichedRows}
            rowId={(r) => r.account}
            columns={columns}
            filterField="eligibility"
            filterLabel="status"
            readySearches={[
              { label: "Ready to message", query: "", filter: "Eligible" },
              { label: "Paused by tickets", query: "", filter: "Support hold" },
              { label: "Opted out", query: "", filter: "Opted out" },
            ]}
            hiddenNote="Click any row to open details, version history, lock or archive."
            onRowClick={(row) => { setSelected(row); setGuided((g) => ({ ...g, searched: true })); }}
            onCreateMissing={(id) => openNewForm(id)}
            sensitiveExportWarning="Verify exported files contain pseudonymous Account IDs only before sharing outside your team."
            bulkActions={(sel, clear) => (
              <>
                <button
                  type="button"
                  className="chipBtn"
                  onClick={() => {
                    const ids = new Set(sel.map((s) => s.account));
                    commit(
                      { ...state, accounts: state.accounts.map((a) => (ids.has(a.account) ? { ...a, ticket: "P1" } : a)) },
                      `Placed P1 hold on ${sel.length} account(s)`
                    );
                    clear();
                  }}
                >
                  Place P1 hold ({sel.length})
                </button>
                <button
                  type="button"
                  className="chipBtn"
                  onClick={() => {
                    const ids = new Set(sel.map((s) => s.account));
                    commit(
                      { ...state, accounts: state.accounts.map((a) => (ids.has(a.account) ? { ...a, archived: true } : a)) },
                      `Archived ${sel.length} account(s)`
                    );
                    clear();
                  }}
                >
                  <Archive size={12} /> Archive ({sel.length})
                </button>
              </>
            )}
            rowActions={(row) => (
              <div className="rowActions">
                <button type="button" onClick={() => openEditForm(row)}>Edit</button>
                <button type="button" onClick={() => duplicateRecord(row)}><Copy size={12} /></button>
              </div>
            )}
          />
        </section>
      )}

      {tab === "dashboard" && (
        <section className="panel">
          <div className="sectionTitle">
            <div>
              <h3><BarChart3 size={17} style={{ display: "inline", marginRight: 6 }} /> Eligibility breakdown (Practice)</h3>
              <small>Policy: max {state.policy.cap} message(s) per 7 days · Channels: {state.policy.channels.join(", ")}</small>
            </div>
            <div className="chipRow" style={{ margin: 0 }}>
              <button type="button" className={"chipBtn" + (chartMode === "chart" ? " selected" : "")} onClick={() => setChartMode("chart")}>Chart view</button>
              <button type="button" className={"chipBtn" + (chartMode === "table" ? " selected" : "")} onClick={() => setChartMode("table")}>Table view</button>
            </div>
          </div>

          {activeAccounts.length === 0 ? (
            <div className="empty">
              <p>No active accounts yet. Load sample data or add one to see the report.</p>
            </div>
          ) : chartMode === "chart" ? (
            <div className="qh-chart" role="img" aria-label="Account counts by outreach eligibility">
              {Object.entries(statusCounts).map(([label, count]) => {
                const pct = Math.max(4, Math.round((count / activeAccounts.length) * 100));
                return (
                  <div key={label} className="qh-bar-row">
                    <span className="qh-bar-label">{label}</span>
                    <div className="qh-bar-track">
                      <span className={"qh-bar-fill" + (label === "Eligible" ? " good" : "")} style={{ width: pct + "%" }} />
                    </div>
                    <b className="qh-num">{count} ({pct}%)</b>
                  </div>
                );
              })}
              <small className="qh-axis-caption">Y-axis: Contact status · X-axis: Share of active practice accounts (n = {activeAccounts.length})</small>
            </div>
          ) : (
            <div className="tableScroll">
              <table>
                <thead><tr><th>Status</th><th className="qh-num">Accounts</th><th className="qh-num">Share</th></tr></thead>
                <tbody>
                  {Object.entries(statusCounts).map(([label, count]) => (
                    <tr key={label}><td>{label}</td><td className="qh-num">{count}</td><td className="qh-num">{Math.round((count / activeAccounts.length) * 100)}%</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="qh-info-card" style={{ marginTop: 18 }}>
            <h4>Preview message templates</h4>
            {Object.entries(SAMPLE_MESSAGE_TEMPLATES).map(([stage, msg]) => (
              <p key={stage}><b>{stage.replace("_", " ")}:</b> {msg}</p>
            ))}
          </div>
        </section>
      )}

      {tab === "import" && (
        <section className="panel qh-stack">
          <h3><UploadCloud size={17} style={{ display: "inline", marginRight: 6 }} /> CSV / Spreadsheet import wizard</h3>
          <p>Paste CSV rows or upload a file. Test run first without saving anything.</p>
          <div className="chipRow">
            <a href="/sample/contacts" download className="chipBtn"><Download size={13} /> Download template</a>
            <button type="button" className="chipBtn" onClick={async () => {
              const txt = await (await fetch("/sample/contacts")).text();
              setRawImport(txt);
            }}>Load sample CSV</button>
          </div>
          <label className="upload">
            <UploadCloud size={20} />
            <span>Select CSV file (max 500 KB)</span>
            <input type="file" accept=".csv,text/csv" onChange={async (e) => {
              const f = e.target.files?.[0];
              if (f) setRawImport(await f.text());
            }} />
          </label>
          <textarea
            rows={5}
            value={rawImport}
            onChange={(e) => setRawImport(e.target.value)}
            placeholder="account,stage,preferred,contacts,consent,ticket,owner"
            aria-label="CSV contents"
          />

          {parsedLines.headers.length > 0 && (
            <div className="qh-info-card">
              <h4>Column matching</h4>
              <div className="qh-two-col">
                {["account", "stage", "preferred", "contacts", "consent", "ticket", "owner"].map((field) => (
                  <label key={field}>
                    {field}
                    <select value={mapping[field] ?? 0} onChange={(e) => setMapping({ ...mapping, [field]: Number(e.target.value) })}>
                      {parsedLines.headers.map((h, i) => <option key={i} value={i}>{h || `Column ${i + 1}`}</option>)}
                    </select>
                  </label>
                ))}
              </div>
              <label style={{ marginTop: 10 }}>Duplicate handling
                <select value={dupMode} onChange={(e) => setDupMode(e.target.value as "skip" | "update")}>
                  <option value="skip">Skip existing Account IDs</option>
                  <option value="update">Update existing Account IDs</option>
                </select>
              </label>
              <div className="chipRow">
                <button type="button" className="pill" onClick={runDryImport}>Test run (preview without saving)</button>
              </div>
            </div>
          )}

          {dryRunResult && (
            <div className="qh-info-card">
              <h4>Preview summary: {dryRunResult.ok.length} valid, {dryRunResult.errors.length} rejected</h4>
              {dryRunResult.errors.length > 0 && (
                <>
                  <ul className="qh-list">
                    {dryRunResult.errors.map((err) => <li key={err.line}>Line {err.line}: {err.reason}</li>)}
                  </ul>
                  <button
                    type="button"
                    className="chipBtn"
                    onClick={() => exportRowsCsv(dryRunResult.errors as unknown as Record<string, unknown>[], [
                      { key: "line", label: "Line" }, { key: "raw", label: "Row text" }, { key: "reason", label: "Reason" },
                    ], "import-errors.csv")}
                  >
                    <Download size={12} /> Download rejected rows CSV
                  </button>
                </>
              )}
              <div className="chipRow">
                <button type="button" className="pill" disabled={!dryRunResult.ok.length} onClick={applyDryImport}>
                  Save {dryRunResult.ok.length} valid row(s)
                </button>
              </div>
            </div>
          )}

          {state.imports.length > 0 && (
            <div className="qh-info-card">
              <h4>Import history</h4>
              {state.imports.map((imp) => (
                <div key={imp.id} className="teamRow">
                  <div>
                    <b>{imp.added} added · {imp.skipped} skipped</b>
                    <small>{formatDate(imp.at, prefs.dateFormat, prefs.timeZone, true)}</small>
                  </div>
                  <button type="button" className="chipBtn" onClick={() => commit({ ...state, accounts: imp.snapshot }, "Undid import")}>
                    <RotateCcw size={12} /> Undo import
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {tab === "trash" && (
        <section className="panel">
          <h3><Trash2 size={17} style={{ display: "inline", marginRight: 6 }} /> Recycle bin</h3>
          <p>Items stay here in your browser until you restore them or empty the bin (30-day retention guidance for teams).</p>
          {state.trash.length === 0 ? (
            <div className="empty"><CheckCircle2 size={28} />Recycle bin is empty.</div>
          ) : (
            <div className="teamList">
              {state.trash.map((item) => (
                <div key={item.account} className="teamRow">
                  <div>
                    <b>{item.account}</b>
                    <small>Removed {formatDate(item.deletedAt, prefs.dateFormat, prefs.timeZone, true)}</small>
                  </div>
                  <button type="button" className="chipBtn" onClick={() => restoreFromTrash(item)}>
                    <RotateCcw size={12} /> Restore
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Record Side Panel Drawer */}
      {selected && (
        <div className="qh-drawer-backdrop" role="dialog" aria-modal="true" aria-label={`Details for ${selected.account}`} onClick={(e) => { if (e.target === e.currentTarget) setSelected(null); }}>
          <aside className="qh-drawer doc-fade-in">
            <header className="qh-drawer-head">
              <div>
                <span className="kicker">{prefs.terms.account.toUpperCase()} DETAILS</span>
                <h2>{selected.account}</h2>
              </div>
              <button type="button" className="iconBtn" aria-label="Close details" onClick={() => setSelected(null)}><X size={16} /></button>
            </header>
            <div className="qh-drawer-body qh-stack">
              <div className="qh-info-card">
                <div className="sectionTitle">
                  <span className={"tag" + (practiceEligibility(selected, state.policy) === "Eligible" ? " good" : "")}>
                    {practiceEligibility(selected, state.policy)}
                  </span>
                  {selected.locked && <span className="tag"><Lock size={11} /> Locked</span>}
                </div>
                <dl className="qh-dl">
                  <div><dt>Stage</dt><dd>{selected.stage.replaceAll("_", " ")}</dd></div>
                  <div><dt>Preferred channel</dt><dd>{selected.preferred.replaceAll("_", " ")}</dd></div>
                  <div><dt>Contacts (7d)</dt><dd>{selected.contacts} message(s)</dd></div>
                  <div><dt>Opted in</dt><dd>{selected.consent === "yes" ? "Yes" : "No"}</dd></div>
                  <div><dt>Ticket severity</dt><dd>{selected.ticket === "none" ? "None" : selected.ticket}</dd></div>
                  <div><dt>Owner</dt><dd>{selected.owner}</dd></div>
                  <div><dt>Target date</dt><dd>{selected.targetDate ? formatDate(selected.targetDate, prefs.dateFormat, prefs.timeZone) : "Not provided"}</dd></div>
                  <div><dt>Estimated value</dt><dd>{selected.estimatedValue ? formatCurrency(selected.estimatedValue, prefs.currency, prefs.numberLocale) : "Not provided"}</dd></div>
                  <div><dt>Notes</dt><dd>{selected.notes || "Not provided"}</dd></div>
                  <div><dt>Last updated</dt><dd>{formatDate(selected.updatedAt, prefs.dateFormat, prefs.timeZone, true)} by {selected.updatedBy}</dd></div>
                </dl>
                <div className="chipRow">
                  <button type="button" className="pill" onClick={() => { openEditForm(selected); setSelected(null); }}>Edit</button>
                  <button type="button" className="chipBtn" onClick={() => duplicateRecord(selected)}><Copy size={12} /> Duplicate</button>
                  <button type="button" className="chipBtn" onClick={() => toggleLock(selected)}>
                    {selected.locked ? <><Unlock size={12} /> Unlock</> : <><Lock size={12} /> Lock</>}
                  </button>
                  <button type="button" className="chipBtn" onClick={() => toggleArchive(selected)}>
                    <Archive size={12} /> {selected.archived ? "Unarchive" : "Archive"}
                  </button>
                  <button type="button" className="chipBtn qh-danger-btn" onClick={() => setConfirmDelete(selected)}>
                    <Trash2 size={12} /> Delete
                  </button>
                </div>
              </div>

              <div className="qh-info-card">
                <h3><History size={15} /> Version history ({selected.versions.length})</h3>
                {selected.versions.length === 0 ? (
                  <small>No previous edits yet. Edit this record to create a restore point.</small>
                ) : (
                  selected.versions.map((v, i) => (
                    <div key={v.at} className="qh-mini-item">
                      <div className="sectionTitle">
                        <small>{formatDate(v.at, prefs.dateFormat, prefs.timeZone, true)}</small>
                        <button type="button" className="chipBtn" onClick={() => restoreVersion(selected, i)}>Restore</button>
                      </div>
                      <small>{Object.entries(v.snapshot).map(([k, val]) => `${k}: ${val}`).join(" · ")}</small>
                    </div>
                  ))
                )}
              </div>
            </div>
          </aside>
        </div>
      )}

      {/* Create / Edit Single-Column Form Dialog */}
      {showForm && (
        <div className="qh-backdrop" role="dialog" aria-modal="true" aria-label={editingId ? `Edit ${editingId}` : "Add practice account"}>
          <form
            className="qh-tour doc-fade-in qh-form"
            onSubmit={(e) => {
              e.preventDefault();
              if (!reviewStep) { if (validateForm()) setReviewStep(true); }
              else saveForm(false);
            }}
          >
            <header className="sectionTitle">
              <h2>{editingId ? `Edit ${editingId}` : `Add ${prefs.terms.account.toLowerCase()}`}</h2>
              <button type="button" className="iconBtn" aria-label="Close form" onClick={() => setShowForm(false)}><X size={16} /></button>
            </header>

            {Object.keys(formErrors).length > 0 && (
              <div className="statusBanner warn" role="alert">
                <b><AlertCircle size={14} style={{ display: "inline", marginRight: 5 }} /> Please fix {Object.keys(formErrors).length} field(s):</b>
                <ul className="qh-list">
                  {Object.values(formErrors).map((msg) => <li key={msg}>{msg}</li>)}
                </ul>
              </div>
            )}
            {formWarnings.map((w) => (
              <div key={w} className="statusBanner" role="status"><small>Warning: {w}</small></div>
            ))}

            {!reviewStep ? (
              <div className="qh-stack-sm" style={{ maxHeight: "60vh", overflowY: "auto", paddingRight: 4 }}>
                <label>Account ID *
                  <input
                    ref={firstErrRef}
                    required
                    disabled={Boolean(editingId)}
                    maxLength={24}
                    value={form.account}
                    onChange={(e) => { setForm({ ...form, account: e.target.value }); setDirty(true); }}
                    onBlur={() => validateForm()}
                    placeholder="For example: AC-00109"
                  />
                  {formErrors.account && <small className="qh-field-err">{formErrors.account}</small>}
                  <small className="qh-help">Pseudonymous code only — no names, emails or phone numbers.</small>
                </label>

                <label>Lifecycle stage *
                  <select value={form.stage} onChange={(e) => { setForm({ ...form, stage: e.target.value as PracticeAccount["stage"] }); setDirty(true); }}>
                    <option value="activation">Activation (onboarding)</option>
                    <option value="reengagement">Re-engagement (win-back)</option>
                    <option value="post_resolution">Post-resolution (after support)</option>
                  </select>
                </label>

                <label>Preferred channel *
                  <select value={form.preferred} onChange={(e) => { setForm({ ...form, preferred: e.target.value as PracticeAccount["preferred"] }); setDirty(true); }}>
                    <option value="email">Email</option>
                    <option value="in_app_badge">In-app badge</option>
                    <option value="sms_push">SMS / push</option>
                  </select>
                </label>

                <label>Contacts in past 7 days *
                  <input
                    type="number"
                    inputMode="numeric"
                    min={0}
                    max={50}
                    value={form.contacts}
                    onChange={(e) => { setForm({ ...form, contacts: e.target.value }); setDirty(true); }}
                    onBlur={() => validateForm()}
                  />
                  {formErrors.contacts && <small className="qh-field-err">{formErrors.contacts}</small>}
                </label>

                <button type="button" className="chipBtn" onClick={() => setShowOptional((o) => !o)} style={{ width: "fit-content" }}>
                  {showOptional ? "Hide optional fields" : "Show optional fields (ticket, consent, date, value, notes)"}
                </button>

                {showOptional && (
                  <>
                    <label>Open ticket severity
                      <select value={form.ticket} onChange={(e) => { setForm({ ...form, ticket: e.target.value as PracticeAccount["ticket"] }); setDirty(true); }}>
                        <option value="none">None</option>
                        <option value="P1">P1 (urgent — pauses outreach)</option>
                        <option value="P2">P2 (high — pauses outreach)</option>
                        <option value="resolved">Resolved</option>
                      </select>
                    </label>
                    <label>Marketing consent
                      <select value={form.consent} onChange={(e) => { setForm({ ...form, consent: e.target.value as "yes" | "no" }); setDirty(true); }}>
                        <option value="yes">Yes (opted in)</option>
                        <option value="no">No (opted out)</option>
                      </select>
                    </label>
                    <label>Target follow-up date (accepts DD/MM/YYYY, YYYY-MM-DD or “10 January 2027”)
                      <input type="text" value={form.targetDate} onChange={(e) => { setForm({ ...form, targetDate: e.target.value }); setDirty(true); }} onBlur={() => validateForm()} />
                      {formErrors.targetDate && <small className="qh-field-err">{formErrors.targetDate}</small>}
                    </label>
                    <label>Estimated account value ({prefs.currency})
                      <input type="number" inputMode="decimal" min={0} value={form.estimatedValue} onChange={(e) => { setForm({ ...form, estimatedValue: e.target.value }); setDirty(true); }} />
                    </label>
                    <label>Internal note
                      <textarea maxLength={240} value={form.notes} onChange={(e) => { setForm({ ...form, notes: e.target.value }); setDirty(true); }} />
                    </label>
                  </>
                )}
              </div>
            ) : (
              <div className="qh-info-card">
                <h3>Review before saving</h3>
                <p><b>{form.account.toUpperCase()}</b> · {form.stage.replaceAll("_", " ")} · {form.preferred} · {form.contacts} contacts/7d · Consent: {form.consent === "yes" ? "Yes" : "No"} · Ticket: {form.ticket}</p>
              </div>
            )}

            <footer className="qh-tour-foot">
              <div className="chipRow">
                {dirty && <small>Draft autosaved</small>}
                <button type="button" className="secondary" onClick={() => (reviewStep ? setReviewStep(false) : setShowForm(false))}>
                  {reviewStep ? "Back to edit" : "Cancel"}
                </button>
              </div>
              <div className="chipRow">
                {reviewStep && !editingId && (
                  <button type="button" className="chipBtn" onClick={() => saveForm(true)}>Save &amp; add another</button>
                )}
                <button type="submit" className="pill">{reviewStep ? "Confirm & save" : "Review entry"}</button>
              </div>
            </footer>
          </form>
        </div>
      )}

      {/* Safe delete confirmation (safe default button = Cancel!) */}
      {confirmDelete && (
        <div className="qh-backdrop" role="dialog" aria-modal="true" aria-label={`Delete ${confirmDelete.account}`}>
          <div className="qh-tour doc-fade-in">
            <h2>Move “{confirmDelete.account}” to Recycle bin?</h2>
            <p>You can restore it anytime from the Recycle bin, or choose Archive instead to keep it in history.</p>
            <footer className="qh-tour-foot">
              <button type="button" className="pill" autoFocus onClick={() => setConfirmDelete(null)}>Cancel (keep record)</button>
              <button type="button" className="chipBtn qh-danger-btn" onClick={() => deleteToTrash(confirmDelete)}>Move to Recycle bin</button>
            </footer>
          </div>
        </div>
      )}
    </div>
  );
}
