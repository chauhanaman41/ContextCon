"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertCircle, Check, Copy, Link2, MailPlus, RefreshCw, Shield, Trash2, Users } from "lucide-react";
import { roles as allRoles } from "@/lib/roles";
import { suggestEmailTypo, formatDate } from "@/lib/format";
import { usePrefs } from "./prefs-provider";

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

const ROLE_PRESETS: { id: string; label: string; desc: string; roles: string[] }[] = [
  { id: "starter", label: "Campaigns (recommended starter)", desc: "Plan & review campaigns only — cannot change policies or delete accounts.", roles: ["lifecycle"] },
  { id: "ops", label: "Policy & imports", desc: "Manage contact limits, brand rules and CSV snapshots.", roles: ["operations"] },
  { id: "support", label: "Support desk", desc: "Pause and resolve urgent P1/P2 ticket holds.", roles: ["support"] },
  { id: "privacy", label: "Privacy reviewer", desc: "Record opt-outs, remove accounts and read the access log.", roles: ["privacy"] },
  { id: "all", label: "All five tools", desc: "Full operational access (only owner can invite/remove members).", roles: allRoles.map((r) => r.id) },
];

export function TeamPanel({ workspaceId }: { workspaceId?: string | null }) {
  const { prefs, pushToast } = usePrefs();
  const [team, setTeam] = useState<TeamData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [email, setEmail] = useState("");
  const [selectedRoles, setSelectedRoles] = useState<string[]>(["lifecycle"]);
  const [busy, setBusy] = useState(false);
  const [newInviteUrl, setNewInviteUrl] = useState("");
  const [copied, setCopied] = useState(false);
  const [confirmExternal, setConfirmExternal] = useState(false);

  const qs = workspaceId ? `?workspace_id=${encodeURIComponent(workspaceId)}` : "";
  const typoSuggestion = suggestEmailTypo(email);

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

  async function issueInvite(targetEmail: string, targetRoles: string[]) {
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
        body: JSON.stringify({ email: targetEmail.trim(), roles: targetRoles }),
      });
      const d = await r.json();
      if (!r.ok) {
        setError(typeof d.detail === "string" ? d.detail : "Could not create invitation.");
        return;
      }
      const link = `${window.location.origin}/invite/${d.invite_token}`;
      setNewInviteUrl(link);
      setEmail("");
      setConfirmExternal(false);
      pushToast({ title: "One-time invite link ready", body: `Expires in 72 hours. Intended for ${targetEmail.trim()}.`, severity: "success" });
      await loadTeam();
    } catch {
      setError("Failed to create invitation. Please retry.");
    } finally {
      setBusy(false);
    }
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!email.trim() || !selectedRoles.length) return;
    void issueInvite(email, selectedRoles);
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
      pushToast({ title: "Invitation revoked", severity: "info" });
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
      pushToast({ title: "Member removed", body: "They immediately lose access to this workspace.", severity: "info" });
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
        <form className="panel teamInviteForm" onSubmit={handleSubmit}>
          <h3><MailPlus size={16} /> Invite a teammate</h3>
          <label htmlFor="invite-email">Teammate email *
            <input
              id="invite-email"
              type="email"
              required
              placeholder="teammate@company.com"
              value={email}
              onChange={(e) => { setEmail(e.target.value); setConfirmExternal(false); }}
            />
          </label>
          {typoSuggestion && (
            <div className="statusBanner" role="status">
              <small>
                Did you mean{" "}
                <button type="button" className="rowLink" onClick={() => setEmail(typoSuggestion)}>
                  {typoSuggestion}
                </button>
                ?
              </small>
            </div>
          )}

          <div className="teamRolePicker">
            <span>Simple role presets</span>
            <div className="chipRow">
              {ROLE_PRESETS.map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  className="chipBtn"
                  title={preset.desc}
                  onClick={() => setSelectedRoles(preset.roles)}
                >
                  {preset.label}
                </button>
              ))}
            </div>
          </div>

          <div className="teamRolePicker">
            <span>Roles to grant (who can see what)</span>
            <div className="chipRow">
              {allRoles.map((r) => {
                const active = selectedRoles.includes(r.id);
                return (
                  <button
                    type="button"
                    key={r.id}
                    className={"chipBtn" + (active ? " selected" : "")}
                    aria-pressed={active}
                    title={r.summary}
                    onClick={() => toggleRole(r.id)}
                  >
                    {active && <Check size={13} />} {r.title}
                  </button>
                );
              })}
            </div>
          </div>

          {email.includes("@") && (
            <div className="statusBanner" role="note">
              <small>Sharing note: <b>{email}</b> will receive <b>{selectedRoles.join(", ")}</b> permissions inside this workspace once they sign in with that verified email.</small>
            </div>
          )}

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
        <h3><Users size={16} /> Workspace members ({team?.members.length || 0})</h3>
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
                    title="Quickly remove departed user"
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
          <h3>Invitations ({team.invites.length})</h3>
          <div className="teamList">
            {team.invites.map((inv) => (
              <div className="teamRow" key={inv.invite_id}>
                <div>
                  <b>{inv.email}</b>
                  <small>{inv.roles.join(", ")} · {inv.expires_at ? `Expires ${formatDate(inv.expires_at, prefs.dateFormat, prefs.timeZone)}` : "No expiry"}</small>
                </div>
                <div className="teamMeta">
                  <span className={"teamBadge " + inv.status}>{inv.status}</span>
                  {inv.status === "pending" && (
                    <button type="button" className="chipBtn" disabled={busy} onClick={() => void revokeInvite(inv.invite_id)}>
                      Revoke
                    </button>
                  )}
                  {(inv.status === "expired" || inv.status === "revoked") && (
                    <button type="button" className="chipBtn" disabled={busy} onClick={() => void issueInvite(inv.email, inv.roles)}>
                      Resend new link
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
