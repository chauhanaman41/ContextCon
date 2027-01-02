"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { UserButton, useUser } from "@clerk/nextjs";
import { Wordmark } from "@/components/site-nav";
import { roles } from "@/lib/roles";
import { Desk } from "@/components/desk";
import { RefreshCw } from "lucide-react";

type Membership = { workspace_id: string; is_owner: boolean; roles: string[] };
type Identity = Membership & {
  user_id: string;
  display_name?: string;
  email?: string;
  auth_mode: "clerk" | "operator";
  workspaces: Membership[];
};

const clerkEnabled = Boolean(process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY);

export default function ToolPage() {
  return clerkEnabled ? <SignedInWorkspace /> : <Workspace />;
}

function SignedInWorkspace() {
  const { user, isLoaded } = useUser();
  if (!isLoaded) return <Entry />;
  if (!user) return <Entry error="Sign in to open your workspace." />;
  return <Workspace key={user.id} userId={user.id} profile={user.firstName || user.username || user.primaryEmailAddress?.emailAddress.split("@")[0]} />;
}

function Entry({ error, retry }: { error?: string; retry?: () => void }) {
  const [waking, setWaking] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setWaking(true), 10000);
    return () => clearTimeout(timer);
  }, []);
  return <div className="welcome">
    <aside className="welcomeArt"><Wordmark /><h1>Space for<br/>the <em>right</em><br/>conversation.</h1></aside>
    <div className="authPanel doc-fade-in">
      <div className="welcomeTopRow"><span className="kicker">YOUR WORKSPACE</span>{clerkEnabled && <UserButton />}</div>
      <h1>{error ? "Workspace unavailable" : "Welcome to Quiet Hours"}</h1>
      {error ? <><p role="alert">{error}</p>
        {retry ? <button className="pill" onClick={retry}>Try again <RefreshCw size={16}/></button> : <Link className="pill" href="/sign-in">Sign in</Link>}
      </> : <p role="status">{waking ? "The workspace service may be waking up. We’ll keep checking your access for up to two minutes." : "Opening your workspace…"}</p>}
    </div>
  </div>;
}

function Workspace({ userId, profile }: { userId?: string; profile?: string }) {
  const [target, setTarget] = useState({ id: "" });
  const [active, setActive] = useState<{ me: Identity; view: string; startTab: number; warning: string }>();
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    const timer = setTimeout(() => controller.abort("timeout"), 120000);
    async function get(path: string, id: string) {
      const url = "/api/proxy/workspace/" + path + (id ? "?workspace_id=" + encodeURIComponent(id) : "");
      // Retry only these two safe startup reads during a cold start.
      for (let attempt = 0; ; attempt++) {
        signal.throwIfAborted();
        try {
          const response = await fetch(url, { cache: "no-store", signal });
          if (attempt >= 2 || ![502, 503, 504].includes(response.status)) return response;
          await response.body?.cancel();
        } catch (error) {
          if (signal.aborted || attempt >= 2) throw error;
        }
        await new Promise(resolve => setTimeout(resolve, 1500 * (attempt + 1)));
      }
    }
    async function open() {
      // Ignore the previous browser-wide name, role and workspace preferences.
      const url = new URL(location.href);
      const requested = url.searchParams.get("role");
      const ws = target.id || url.searchParams.get("workspace_id") || "";
      const response = await get("me", ws);
      if (!response.ok) {
        if (response.status === 403) throw Error("Access to this workspace has changed. Retry to open your current workspace.");
        if (response.status === 401) throw Error("Your session expired. Sign in again.");
        throw Error("Could not load your membership. Check the workspace service and AMP connection.");
      }
      const me: Identity = await response.json();
      if (!me.workspace_id || !Array.isArray(me.roles) || (ws && me.workspace_id !== ws) ||
          (userId ? me.auth_mode !== "clerk" || me.user_id !== userId : me.auth_mode !== "operator")) {
        throw Error("Could not verify the current workspace. Sign in again.");
      }
      const allowed = roles.filter(r => me.roles.includes(r.id));
      if (!allowed.length) throw Error("No tools are assigned to this account. Ask your workspace owner for access.");
      const res = await get("status", me.workspace_id);
      const status = await res.json();
      if (!res.ok || !status.amp_reachable || status.workspace_id !== me.workspace_id) {
        throw Error(status.amp_error || "Could not connect to this workspace. Check AMP and retry.");
      }
      const reviewing = ["approved", "measured"].includes(status.plan_status);
      const setup = !reviewing && (!status.has_policy || !status.snapshot_fresh);
      const view = allowed.find(r => r.id === requested) ||
        allowed.find(r => r.id === (setup ? "operations" : "lifecycle")) || allowed[0];
      signal.throwIfAborted();
      url.searchParams.delete("role");
      if (target.id) url.searchParams.set("workspace_id", me.workspace_id);
      history.replaceState(history.state, "", url);
      const startTab = view.id === "operations" && status.has_policy && !status.snapshot_fresh ? 1 :
        view.id === "lifecycle" && status.plan_status === "measured" ? 2 : 0;
      setActive({ me, view: view.id, startTab, warning: status.specialist_keys_configured ? "" :
        "Campaign planning needs Meko specialist credentials. You can still manage the workspace." });
    }
    open().catch(e => {
      if (!signal.aborted) setError(e.message || "Unable to load workspace.");
      else if (signal.reason === "timeout") setError("The workspace took too long to respond. Please retry.");
    }).finally(() => clearTimeout(timer));
    return () => { clearTimeout(timer); controller.abort(); };
  }, [target, userId]);

  function changeWorkspace(id: string) {
    if (!id) history.replaceState(history.state, "", "/tool");
    setActive(undefined);
    setError("");
    setTarget({ id });
  }
  if (!active) return <Entry error={error} retry={() => changeWorkspace("")} />;
  const { me, view, warning } = active;
  const choice = roles.find(r => r.id === view)!;
  const name = profile || me.display_name?.trim() || me.email?.split("@")[0] || (me.is_owner ? "Owner" : "Teammate");
  return <Desk key={me.workspace_id + ":" + view} role={choice} name={name} startTab={active.startTab}
    workspaceId={me.workspace_id} isOwner={me.is_owner} grantedRoles={me.roles}
    clerk={me.auth_mode === "clerk"} warning={warning}
    workspaces={me.workspaces} changeWorkspace={changeWorkspace}
    switchRole={next => {
      if (me.roles.includes(next) && roles.some(r => r.id === next)) setActive({ ...active, view: next, startTab: 0 });
    }} />;
}
