"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { UserButton } from "@clerk/nextjs";
import { Valley } from "@/components/valley";
import { Wordmark } from "@/components/site-nav";
import { roles } from "@/lib/roles";
import { Desk } from "@/components/desk";
import { AlertCircle, ArrowRight, Check, CheckCircle2, RefreshCw, Shield } from "lucide-react";

type WorkspaceMe = {
  user_id: string;
  email?: string | null;
  display_name?: string | null;
  workspace_id: string;
  is_owner: boolean;
  roles: string[];
  workspaces?: Array<{ workspace_id: string; is_owner: boolean; roles: string[] }>;
  auth_mode: "clerk" | "operator";
};

type WorkspaceStatus = {
  granted_roles?: string[];
  specialist_keys_configured?: boolean;
  amp_reachable?: boolean;
  amp_error?: string | null;
  has_policy?: boolean;
  snapshot_fresh?: boolean;
  account_count?: number;
  eligible_count?: number;
  is_owner?: boolean;
  workspace_id?: string | null;
};

const clerkEnabled = Boolean(process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY);

export default function ToolPage() {
  const [name, setName] = useState("");
  const [role, select] = useState("");
  const [active, enter] = useState(false);
  const [me, setMe] = useState<WorkspaceMe | null>(null);
  const [workspaceId, setWorkspaceId] = useState<string | null>(null);
  const [status, setStatus] = useState<WorkspaceStatus | null>(null);
  const [checking, setChecking] = useState(false);

  async function checkStatus(targetWs?: string | null) {
    setChecking(true);
    const qs = targetWs ? `?workspace_id=${encodeURIComponent(targetWs)}` : "";
    try {
      const [meRes, statusRes] = await Promise.all([
        fetch(`/api/proxy/workspace/me${qs}`, { cache: "no-store" }),
        fetch(`/api/proxy/workspace/status${qs}`, { cache: "no-store" }),
      ]);
      if (meRes.ok) {
        const meData: WorkspaceMe = await meRes.json();
        setMe(meData);
        if (meData.workspace_id && meData.workspace_id !== "operator_default") {
          setWorkspaceId(meData.workspace_id);
          sessionStorage.setItem("qh-workspace-id", meData.workspace_id);
        }
        if (meData.display_name && !sessionStorage.getItem("qh-name")) {
          setName(meData.display_name);
        } else if (meData.email && !sessionStorage.getItem("qh-name")) {
          setName(meData.email.split("@")[0]);
        }
      }
      const d = await statusRes.json();
      if (statusRes.ok) setStatus(d);
      else
        setStatus({
          amp_reachable: false,
          amp_error: typeof d.detail === "string" ? d.detail : "Unable to reach workspace status endpoint.",
        });
    } catch {
      setStatus({
        amp_reachable: false,
        amp_error: "Backend proxy is unreachable. Start FastAPI and refresh.",
      });
    } finally {
      setChecking(false);
    }
  }

  useEffect(() => {
    const requested = new URLSearchParams(location.search).get("role");
    const saved = sessionStorage.getItem("qh-name") || "";
    const savedWs = sessionStorage.getItem("qh-workspace-id") || null;
    const id = requested || sessionStorage.getItem("qh-role") || "";
    setName(saved);
    if (savedWs) setWorkspaceId(savedWs);
    if (roles.some((r) => r.id === id)) {
      select(id);
      enter(Boolean(saved && !requested));
    }
    void checkStatus(savedWs);
  }, []);

  const choice = roles.find((r) => r.id === role);
  const granted = me?.roles?.length ? me.roles : status?.granted_roles;
  const isOwner = Boolean(me?.is_owner ?? status?.is_owner);
  const roleAllowed = (id: string) => !granted || granted.includes(id);

  function switchRole(nextRole: string) {
    if (!roles.some((r) => r.id === nextRole)) return;
    sessionStorage.setItem("qh-role", nextRole);
    select(nextRole);
    enter(true);
  }

  function enterAllRoles() {
    const firstAllowed = granted?.find((g) => roles.some((r) => r.id === g)) || "lifecycle";
    const resolvedName = name.trim() || me?.display_name || me?.email?.split("@")[0] || "Owner";
    sessionStorage.setItem("qh-name", resolvedName);
    sessionStorage.setItem("qh-role", firstAllowed);
    setName(resolvedName);
    select(firstAllowed);
    enter(true);
  }

  if (active && choice) {
    return (
      <Desk
        key={`${workspaceId || "default"}:${role}`}
        name={name || me?.display_name || me?.email || "Owner"}
        role={choice}
        workspaceId={workspaceId}
        isOwner={isOwner}
        grantedRoles={granted}
        switchRole={switchRole}
        leave={() => {
          enter(false);
          sessionStorage.removeItem("qh-role");
          history.replaceState(null, "", "/tool");
        }}
      />
    );
  }

  const ready = Boolean(status?.amp_reachable && status?.specialist_keys_configured);

  return (
    <div className="welcome">
      <aside className="welcomeArt">
        <Valley />
        <Wordmark />
        <h1>
          Space for
          <br />
          the <em>right</em>
          <br />
          conversation.
        </h1>
      </aside>
      <form
        className="doc-fade-in"
        onSubmit={(e) => {
          e.preventDefault();
          if (!choice || !name.trim()) return;
          sessionStorage.setItem("qh-name", name.trim());
          sessionStorage.setItem("qh-role", role);
          history.replaceState(null, "", "/tool");
          setName(name.trim());
          enter(true);
        }}
      >
        <div className="welcomeTopRow">
          <div className="kicker">YOUR WORKSPACE</div>
          {clerkEnabled && <UserButton />}
        </div>
        <h1>Welcome to Quiet Hours</h1>
        <p>
          {isOwner
            ? "You own this workspace with access to all five roles. Run everything solo or invite teammates optionally inside the workspace."
            : "Tell us how you work. We’ll tailor your tools and starting view."}
        </p>

        {me && (me.email || me.is_owner) && (
          <div className="ownerBanner">
            <Shield size={15} />
            <span>
              <b>{me.is_owner ? "Workspace Owner · All 5 roles" : "Team member"}</b>
              {me.email ? ` · ${me.email}` : ""}
            </span>
          </div>
        )}

        {me?.workspaces && me.workspaces.length > 1 && (
          <label htmlFor="workspace-switch">
            Active workspace
            <select
              id="workspace-switch"
              value={workspaceId || ""}
              onChange={(e) => {
                const next = e.target.value || null;
                setWorkspaceId(next);
                if (next) sessionStorage.setItem("qh-workspace-id", next);
                else sessionStorage.removeItem("qh-workspace-id");
                void checkStatus(next);
              }}
            >
              {me.workspaces.map((ws) => (
                <option key={ws.workspace_id} value={ws.workspace_id}>
                  {ws.is_owner ? "My workspace (Owner)" : "Invited workspace"} · {ws.workspace_id.slice(-6)}
                </option>
              ))}
            </select>
          </label>
        )}

        {status && (
          <div className={"statusBanner " + (ready ? "ok" : "warn")} role="status">
            <div className="statusHead">
              {ready ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
              <b>{ready ? "Connected to Meko Cloud & AMP" : "Setup check needs attention"}</b>
              <button
                type="button"
                className="iconBtn"
                aria-label="Recheck connection"
                title="Recheck connection"
                disabled={checking}
                onClick={() => void checkStatus(workspaceId)}
              >
                <RefreshCw size={14} className={checking ? "animate-spin" : ""} />
              </button>
            </div>
            {ready ? (
              <small>
                {status.account_count
                  ? `${status.account_count} account(s) loaded · ${status.eligible_count} eligible`
                  : "Workspace empty — start in Marketing operations to set policy & import CSV."}
                {!status.has_policy ? " Policy not set yet." : ""}
                {status.has_policy && !status.snapshot_fresh ? " Snapshot refresh needed." : ""}
              </small>
            ) : (
              <small>
                {status.amp_error ||
                  (!status.specialist_keys_configured
                    ? "One or more specialist Meko keys (MEKO_*_KEY) are missing."
                    : "Check backend setup.")}{" "}
                <Link href="/docs" className="underline underline-offset-2">
                  Field guide
                </Link>
              </small>
            )}
          </div>
        )}

        {isOwner && ready && (
          <button type="button" className="pill ownerCta" onClick={enterAllRoles}>
            Open All-Roles workspace <ArrowRight size={17} />
          </button>
        )}

        <label htmlFor="username">What should we call you?</label>
        <input
          id="username"
          required
          autoComplete="nickname"
          placeholder="Your name"
          maxLength={40}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <fieldset>
          <legend>Which starting view do you want?</legend>
          {roles.map((r) => {
            const allowed = roleAllowed(r.id);
            return (
              <label className={"option" + (!allowed ? " restricted" : "")} key={r.id}>
                <input
                  type="radio"
                  name="role"
                  required
                  value={r.id}
                  checked={role === r.id}
                  onChange={() => select(r.id)}
                />
                <r.icon />
                <span>
                  <b>
                    {r.title}
                    {!allowed && <em className="roleNote"> · not granted</em>}
                  </b>
                  <small>{r.summary}</small>
                </span>
                <span className="radio">{role === r.id && <Check size={14} />}</span>
              </label>
            );
          })}
        </fieldset>
        <button className="pill" disabled={!name.trim() || !choice}>
          Enter workspace <ArrowRight size={17} />
        </button>
        <small className="footnote">
          {me?.auth_mode === "clerk"
            ? "Access is enforced server-side from your signed-in account and workspace membership."
            : "Saved for this browser session. Your role preference doesn’t grant access."}
        </small>
      </form>
    </div>
  );
}
