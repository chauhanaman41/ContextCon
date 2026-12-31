"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertCircle, Check, Copy, Link2, MailPlus, RefreshCw, Shield, Trash2, Users } from "lucide-react";
import { roles as allRoles } from "@/lib/roles";

type Member = {
  user_id: string;
  email: string | null;
  display_name: string | null;
  is_owner: boolean;
  roles: string[];
};

type Invite = {
  invite_id: string;
  email: string;
  roles: string[];
  status: "pending" | "accepted" | "revoked" | "expired";
  created_at?: string | null;
  expires_at?: string | null;
};

type TeamData = {
  workspace_id: string;
  is_owner: boolean;
  members: Member[];
  invites: Invite[];
};

export function TeamPanel({ workspaceId }: { workspaceId?: string | null }) {
  const [team, setTeam] = useState<TeamData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [email, setEmail] = useState("");
  const [selectedRoles, setSelectedRoles] = useState<string[]>(["lifecycle"]);
  const [busy, setBusy] = useState(false);
  const [newInviteUrl, setNewInviteUrl] = useState("");
  const [copied, setCopied] = useState(false);

  const qs = workspaceId ? `?workspace_id=${encodeURIComponent(workspaceId)}` : "";

  const loadTeam = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const r = await fetch(`/api/proxy/workspace/team${qs}`, { cache: "no-store" });
      const d = await r.json();
      if (!r.ok) {
        setError(typeof d.detail === "string" ? d.detail : "Unable to load team.");
        return;
      }
      setTeam(d);
    } catch {
      setError("Could not reach the backend to load team members.");
    } finally {
      setLoading(false);
    }
  }, [qs]);

  useEffect(() => {
    void loadTeam();
  }, [loadTeam]);

  function toggleRole(id: string) {
    setSelectedRoles((prev) =>
      prev.includes(id) ? (prev.length > 1 ? prev.filter((r) => r !== id) : prev) : [...prev, id]
    );
  }

  async function sendInvite(e: React.FormEvent) {
    e.preventDefault();
    if (!email.trim() || !selectedRoles.length) return;
    setBusy(true);
    setError("");
    setNewInviteUrl("");
    try {
      const r = await fetch(`/api/proxy/workspace/invites${qs}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": crypto.randomUUID(),
        },
        body: JSON.stringify({ email: email.trim(), roles: selectedRoles }),
      });
      const d = await r.json();
      if (!r.ok) {
        setError(typeof d.detail === "string" ? d.detail : "Could not create invitation.");
        return;
      }
      const link = `${window.location.origin}/invite/${d.invite_token}`;
      setNewInviteUrl(link);
      setEmail("");
      await loadTeam();
    } catch {
      setError("Failed to create invitation. Please retry.");
    } finally {
      setBusy(false);
    }
  }

  async function revokeInvite(inviteId: string) {
    setBusy(true);
    setError("");
    try {
      const r = await fetch(`/api/proxy/workspace/invites/${encodeURIComponent(inviteId)}/revoke${qs}`, {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
      });
      if (!r.ok) {
        const d = await r.json().catch(() => ({}));
        setError(typeof d.detail === "string" ? d.detail : "Could not revoke invitation.");
        return;
      }
      await loadTeam();
    } finally {
      setBusy(false);
    }
  }

  async function removeMember(userId: string) {
    setBusy(true);
    setError("");
    try {
      const r = await fetch(`/api/proxy/workspace/members/${encodeURIComponent(userId)}/remove${qs}`, {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
      });
      if (!r.ok) {
        const d = await r.json().catch(() => ({}));
        setError(typeof d.detail === "string" ? d.detail : "Could not remove member.");
        return;
      }
      await loadTeam();
    } finally {
      setBusy(false);
    }
  }

  async function copyLink() {
    if (!newInviteUrl) return;
    await navigator.clipboard.writeText(newInviteUrl);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  return (
    <div className="teamPanel doc-fade-in">
      <div className="teamHeader">
        <div>
          <div className="kicker">OPTIONAL COLLABORATION</div>
          <h2>Team &amp; invitations</h2>
          <p>
            Inviting teammates is completely optional. As workspace owner, you already have access to all five roles.
          </p>
        </div>
        <button type="button" className="iconBtn" aria-label="Refresh team" disabled={loading} onClick={() => void loadTeam()}>
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
        </button>
      </div>

      {error && (
        <div className="statusBanner warn" role="alert">
          <div className="statusHead">
            <AlertCircle size={16} />
            <b>{error}</b>
          </div>
        </div>
      )}

      {team?.is_owner && (
        <form className="panel teamInviteForm" onSubmit={(e) => void sendInvite(e)}>
          <h3><MailPlus size={16} /> Invite a teammate</h3>
          <label htmlFor="invite-email">Teammate email</label>
          <input
            id="invite-email"
            type="email"
            required
            placeholder="teammate@company.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <div className="teamRolePicker">
            <span>Roles to grant</span>
            <div className="chipRow">
              {allRoles.map((r) => {
                const active = selectedRoles.includes(r.id);
                return (
                  <button
                    type="button"
                    key={r.id}
                    className={"chipBtn" + (active ? " selected" : "")}
                    aria-pressed={active}
                    onClick={() => toggleRole(r.id)}
                  >
                    {active && <Check size={13} />} {r.title}
                  </button>
                );
              })}
            </div>
          </div>
          <button type="submit" className="pill" disabled={busy || !email.trim()}>
            <Link2 size={15} /> {busy ? "Creating link…" : "Create one-time invite link"}
          </button>

          {newInviteUrl && (
            <div className="inviteLinkBox" role="status">
              <small>Share this one-time link with your teammate (expires in 72 hours):</small>
              <div className="inviteLinkRow">
                <code>{newInviteUrl}</code>
                <button type="button" className="chipBtn" onClick={() => void copyLink()}>
                  {copied ? <Check size={13} /> : <Copy size={13} />} {copied ? "Copied" : "Copy"}
                </button>
              </div>
            </div>
          )}
        </form>
      )}

      <div className="panel">
        <h3><Users size={16} /> Workspace members</h3>
        <div className="teamList">
          {(team?.members || []).map((m) => (
            <div className="teamRow" key={m.user_id}>
              <div>
                <b>{m.display_name || m.email || m.user_id}</b>
                {m.email && <small>{m.email}</small>}
              </div>
              <div className="teamMeta">
                <span className={"teamBadge" + (m.is_owner ? " owner" : "")}>
                  {m.is_owner ? <><Shield size={12} /> Owner · All roles</> : m.roles.join(", ")}
                </span>
                {team?.is_owner && !m.is_owner && (
                  <button
                    type="button"
                    className="iconBtn danger"
                    aria-label="Remove member"
                    disabled={busy}
                    onClick={() => void removeMember(m.user_id)}
                  >
                    <Trash2 size={14} />
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>

      {team?.is_owner && team.invites.length > 0 && (
        <div className="panel">
          <h3>Invitations</h3>
          <div className="teamList">
            {team.invites.map((inv) => (
              <div className="teamRow" key={inv.invite_id}>
                <div>
                  <b>{inv.email}</b>
                  <small>{inv.roles.join(", ")}</small>
                </div>
                <div className="teamMeta">
                  <span className={"teamBadge " + inv.status}>{inv.status}</span>
                  {inv.status === "pending" && (
                    <button
                      type="button"
                      className="chipBtn"
                      disabled={busy}
                      onClick={() => void revokeInvite(inv.invite_id)}
                    >
                      Revoke
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
