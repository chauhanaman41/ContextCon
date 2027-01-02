"""Per-user workspaces, owner auto-provisioning, optional invites, rate limits, and async jobs."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Any

from psycopg.types.json import Jsonb

from src.auth.clerk import Principal

ALL_ROLES: tuple[str, ...] = ("lifecycle", "operations", "support", "sales", "privacy")
VALID_ROLE_SET = frozenset(ALL_ROLES)


class RateLimitError(RuntimeError):
    """Raised when a user or workspace exceeds configured request/plan quotas."""


class PermissionDeniedError(RuntimeError):
    """Raised when a signed-in user lacks required workspace ownership or role."""


class InviteError(ValueError):
    """Raised when an invitation token is invalid, expired, revoked, or mismatched."""


@dataclass(frozen=True)
class WorkspaceMembership:
    workspace_id: str
    tenant_key: str
    user_id: str
    email: str | None
    display_name: str | None
    is_owner: bool
    roles: tuple[str, ...]
    is_operator: bool = False


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _make_workspace_id(user_id: str) -> str:
    digest = hashlib.sha256(f"qh-ws:{user_id}".encode("utf-8")).hexdigest()[:20]
    return f"ws_{digest}"


def tenant_key_for_workspace(base_tenant: str, workspace_id: str | None) -> str:
    """Keep legacy single-tenant operator on base_tenant; isolate Clerk workspaces per ID."""
    if not workspace_id:
        return base_tenant
    return f"{base_tenant}:ws:{workspace_id}"


def member_roles(row: dict[str, Any]) -> tuple[str, ...]:
    """An owner's tools never depend on a previous invitation or UI selection."""
    if row["is_owner"]:
        return ALL_ROLES
    return tuple(role for role in ALL_ROLES if role in (row["roles"] or []))


def ensure_membership(
    conn: Any,
    principal: Principal,
    *,
    base_tenant: str,
    operator_roles: tuple[str, ...],
    requested_workspace_id: str | None = None,
) -> WorkspaceMembership:
    """Resolve authenticated caller to a real workspace & server-enforced roles.

    - Headless operator token keeps legacy base_tenant and configured QH_WORKSPACE_ROLES.
    - First time a Clerk user arrives, auto-provisions an isolated workspace where they
      are the owner with ALL five roles so they can run everything solo if desired.
    - If a user belongs to multiple workspaces (e.g., accepted a teammate invite), they
      can only switch to a workspace where a real `workspace_members` row exists for them.
    """
    if principal.is_operator:
        granted = tuple(r for r in ALL_ROLES if r in operator_roles)
        return WorkspaceMembership(
            workspace_id="operator_default",
            tenant_key=base_tenant,
            user_id=principal.user_id,
            email=principal.email,
            display_name=principal.display_name or "Operator",
            is_owner=True,
            roles=granted,
            is_operator=True,
        )

    # Check if caller explicitly requested a workspace they belong to.
    if requested_workspace_id:
        row = conn.execute(
            """SELECT workspace_id, email, display_name, is_owner, roles
               FROM qh_control.workspace_members
               WHERE workspace_id = %s AND user_id = %s""",
            (requested_workspace_id, principal.user_id),
        ).fetchone()
        if not row:
            raise PermissionDeniedError("You do not have access to that workspace.")
        roles = member_roles(row)
        return WorkspaceMembership(
            workspace_id=row["workspace_id"],
            tenant_key=tenant_key_for_workspace(base_tenant, row["workspace_id"]),
            user_id=principal.user_id,
            email=row["email"] or principal.email,
            display_name=row["display_name"] or principal.display_name,
            is_owner=bool(row["is_owner"]),
            roles=roles,
        )

    # Look up active workspace binding for this user.
    active = conn.execute(
        "SELECT workspace_id FROM qh_control.user_workspaces WHERE user_id = %s",
        (principal.user_id,),
    ).fetchone()

    if active:
        ws_id = active["workspace_id"]
        member = conn.execute(
            """SELECT workspace_id, email, display_name, is_owner, roles
               FROM qh_control.workspace_members
               WHERE workspace_id = %s AND user_id = %s""",
            (ws_id, principal.user_id),
        ).fetchone()
        if member:
            if (principal.email and principal.email != member["email"]) or (
                principal.display_name and principal.display_name != member["display_name"]
            ):
                conn.execute(
                    """UPDATE qh_control.workspace_members
                       SET email = COALESCE(%s, email), display_name = COALESCE(%s, display_name)
                       WHERE workspace_id = %s AND user_id = %s""",
                    (principal.email, principal.display_name, ws_id, principal.user_id),
                )
            roles = member_roles(member)
            return WorkspaceMembership(
                workspace_id=member["workspace_id"],
                tenant_key=tenant_key_for_workspace(base_tenant, member["workspace_id"]),
                user_id=principal.user_id,
                email=principal.email or member["email"],
                display_name=principal.display_name or member["display_name"],
                is_owner=bool(member["is_owner"]),
                roles=roles,
            )

    # First sign-in (or removed from previous active workspace): provision personal owner workspace.
    ws_id = _make_workspace_id(principal.user_id)
    conn.execute(
        """INSERT INTO qh_control.user_workspaces (user_id, workspace_id, email, display_name)
           VALUES (%s, %s, %s, %s)
           ON CONFLICT (user_id) DO UPDATE SET
               workspace_id = EXCLUDED.workspace_id,
               email = COALESCE(EXCLUDED.email, qh_control.user_workspaces.email),
               display_name = COALESCE(EXCLUDED.display_name, qh_control.user_workspaces.display_name)""",
        (principal.user_id, ws_id, principal.email, principal.display_name),
    )
    conn.execute(
        """INSERT INTO qh_control.workspace_members
               (workspace_id, user_id, email, display_name, is_owner, roles)
           VALUES (%s, %s, %s, %s, true, %s)
           ON CONFLICT (workspace_id, user_id) DO UPDATE SET
               is_owner = true,
               roles = EXCLUDED.roles""",
        (ws_id, principal.user_id, principal.email, principal.display_name, list(ALL_ROLES)),
    )
    return WorkspaceMembership(
        workspace_id=ws_id,
        tenant_key=tenant_key_for_workspace(base_tenant, ws_id),
        user_id=principal.user_id,
        email=principal.email,
        display_name=principal.display_name,
        is_owner=True,
        roles=ALL_ROLES,
    )


def list_user_workspaces(conn: Any, user_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT workspace_id, is_owner, roles, email, display_name, created_at
           FROM qh_control.workspace_members
           WHERE user_id = %s
           ORDER BY is_owner DESC, created_at ASC""",
        (user_id,),
    ).fetchall()
    return [
        {
            "workspace_id": r["workspace_id"],
            "is_owner": bool(r["is_owner"]),
            "roles": list(member_roles(r)),
            "created_at": r["created_at"].isoformat() if r.get("created_at") else None,
        }
        for r in rows
    ]


def list_team(conn: Any, membership: WorkspaceMembership) -> dict[str, Any]:
    members = conn.execute(
        """SELECT user_id, email, display_name, is_owner, roles, invited_by, created_at
           FROM qh_control.workspace_members
           WHERE workspace_id = %s
           ORDER BY is_owner DESC, created_at ASC""",
        (membership.workspace_id,),
    ).fetchall()
    invites = []
    if membership.is_owner:
        rows = conn.execute(
            """SELECT invite_id, email, roles, invited_by, created_at, expires_at,
                      accepted_at, accepted_by, revoked_at
               FROM qh_control.workspace_invites
               WHERE workspace_id = %s
               ORDER BY created_at DESC
               LIMIT 50""",
            (membership.workspace_id,),
        ).fetchall()
        now = datetime.now(timezone.utc)
        for r in rows:
            status = (
                "revoked"
                if r["revoked_at"]
                else "accepted"
                if r["accepted_at"]
                else "expired"
                if r["expires_at"] and r["expires_at"] <= now
                else "pending"
            )
            invites.append({
                "invite_id": r["invite_id"],
                "email": r["email"],
                "roles": list(r["roles"] or []),
                "status": status,
                "created_at": r["created_at"].isoformat() if r.get("created_at") else None,
                "expires_at": r["expires_at"].isoformat() if r.get("expires_at") else None,
                "accepted_at": r["accepted_at"].isoformat() if r.get("accepted_at") else None,
            })
    return {
        "workspace_id": membership.workspace_id,
        "is_owner": membership.is_owner,
        "members": [
            {
                "user_id": m["user_id"],
                "email": m["email"],
                "display_name": m["display_name"],
                "is_owner": bool(m["is_owner"]),
                "roles": list(member_roles(m)),
                "created_at": m["created_at"].isoformat() if m.get("created_at") else None,
            }
            for m in members
        ],
        "invites": invites,
    }


def create_invite(
    conn: Any,
    membership: WorkspaceMembership,
    *,
    email: str,
    roles: list[str],
    ttl_hours: int = 72,
) -> dict[str, Any]:
    if not membership.is_owner:
        raise PermissionDeniedError("Only the workspace owner can invite teammates.")
    if membership.email and membership.email.lower() == email.strip().lower():
        raise InviteError("You already own this workspace.")
    cleaned_email = email.strip().lower()
    if "@" not in cleaned_email or "." not in cleaned_email.split("@")[-1]:
        raise InviteError("Enter a valid teammate email address.")
    cleaned_roles = sorted({r.strip() for r in roles if r.strip() in VALID_ROLE_SET})
    if not cleaned_roles:
        raise InviteError("Select at least one valid role for the invitation.")

    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_token(raw_token)
    invite_id = f"inv_{secrets.token_hex(8)}"
    expires_at = datetime.now(timezone.utc) + timedelta(hours=ttl_hours)

    conn.execute(
        """INSERT INTO qh_control.workspace_invites
               (invite_id, workspace_id, email, roles, token_hash, invited_by, expires_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (invite_id, membership.workspace_id, cleaned_email, cleaned_roles, token_hash, membership.user_id, expires_at),
    )
    return {
        "invite_id": invite_id,
        "email": cleaned_email,
        "roles": cleaned_roles,
        "expires_at": expires_at.isoformat(),
        "invite_token": raw_token,
        "status": "pending",
    }


def revoke_invite(conn: Any, membership: WorkspaceMembership, invite_id: str) -> dict[str, Any]:
    if not membership.is_owner:
        raise PermissionDeniedError("Only the workspace owner can revoke invitations.")
    res = conn.execute(
        """UPDATE qh_control.workspace_invites
           SET revoked_at = now()
           WHERE workspace_id = %s AND invite_id = %s AND accepted_at IS NULL AND revoked_at IS NULL""",
        (membership.workspace_id, invite_id),
    )
    if res.rowcount != 1:
        raise InviteError("Pending invitation not found or already accepted/revoked.")
    return {"invite_id": invite_id, "status": "revoked"}


def remove_member(conn: Any, membership: WorkspaceMembership, target_user_id: str) -> dict[str, Any]:
    if not membership.is_owner:
        raise PermissionDeniedError("Only the workspace owner can remove members.")
    if target_user_id == membership.user_id:
        raise InviteError("The workspace owner cannot remove themselves.")
    res = conn.execute(
        """DELETE FROM qh_control.workspace_members
           WHERE workspace_id = %s AND user_id = %s AND is_owner = false""",
        (membership.workspace_id, target_user_id),
    )
    if res.rowcount != 1:
        raise InviteError("Member not found or cannot be removed.")
    return {"user_id": target_user_id, "removed": True}


def accept_invite(conn: Any, principal: Principal, raw_token: str) -> dict[str, Any]:
    if principal.is_operator:
        raise InviteError("Sign in with a personal account to accept an invitation.")
    token = raw_token.strip()
    if len(token) < 16:
        raise InviteError("Invalid invitation token.")
    token_hash = _hash_token(token)
    inv = conn.execute(
        """SELECT invite_id, workspace_id, email, roles, invited_by, expires_at,
                  accepted_at, revoked_at
           FROM qh_control.workspace_invites
           WHERE token_hash = %s
           FOR UPDATE""",
        (token_hash,),
    ).fetchone()
    if not inv:
        raise InviteError("Invitation link not found.")
    if inv["revoked_at"]:
        raise InviteError("This invitation has been revoked.")
    if inv["accepted_at"]:
        raise InviteError("This invitation has already been used.")
    if inv["expires_at"] <= datetime.now(timezone.utc):
        raise InviteError("This invitation has expired.")
    if not principal.email or principal.email.lower() != inv["email"].lower():
        raise PermissionDeniedError("Sign in with the verified email this invitation was issued to.")
    if inv["invited_by"] == principal.user_id or inv["workspace_id"] == _make_workspace_id(principal.user_id):
        raise InviteError("You already own this workspace.")

    roles = sorted({r for r in (inv["roles"] or []) if r in VALID_ROLE_SET})
    conn.execute(
        """INSERT INTO qh_control.workspace_members
               (workspace_id, user_id, email, display_name, is_owner, roles, invited_by)
           VALUES (%s, %s, %s, %s, false, %s, %s)
           ON CONFLICT (workspace_id, user_id) DO UPDATE SET
               roles = EXCLUDED.roles,
               email = COALESCE(EXCLUDED.email, qh_control.workspace_members.email),
               display_name = COALESCE(EXCLUDED.display_name, qh_control.workspace_members.display_name)""",
        (inv["workspace_id"], principal.user_id, principal.email or inv["email"], principal.display_name, roles, inv["invited_by"]),
    )
    conn.execute(
        """UPDATE qh_control.workspace_invites
           SET accepted_at = now(), accepted_by = %s
           WHERE invite_id = %s""",
        (principal.user_id, inv["invite_id"]),
    )
    conn.execute(
        """INSERT INTO qh_control.user_workspaces (user_id, workspace_id, email, display_name)
           VALUES (%s, %s, %s, %s)
           ON CONFLICT (user_id) DO UPDATE SET
               workspace_id = EXCLUDED.workspace_id,
               email = COALESCE(EXCLUDED.email, qh_control.user_workspaces.email),
               display_name = COALESCE(EXCLUDED.display_name, qh_control.user_workspaces.display_name)""",
        (principal.user_id, inv["workspace_id"], principal.email or inv["email"], principal.display_name),
    )
    return {
        "workspace_id": inv["workspace_id"],
        "roles": roles,
        "accepted": True,
    }


def enforce_rate_limit(
    conn: Any,
    *,
    workspace_id: str,
    user_id: str,
    action: str,
    plan_limit_per_hour: int,
    mutation_limit_per_minute: int,
) -> None:
    """Protect shared free-tier Meko & Gemini quotas with persistent sliding-window caps."""
    if action == "plan":
        row = conn.execute(
            """SELECT count(*) AS cnt FROM qh_control.workspace_rate_events
               WHERE workspace_id = %s AND action = 'plan'
                 AND at > now() - interval '1 hour'""",
            (workspace_id,),
        ).fetchone()
        if row and int(row["cnt"]) >= plan_limit_per_hour:
            raise RateLimitError(
                f"Plan limit reached ({plan_limit_per_hour} multi-agent plans per hour per workspace). Try again shortly."
            )
    else:
        row = conn.execute(
            """SELECT count(*) AS cnt FROM qh_control.workspace_rate_events
               WHERE user_id = %s AND at > now() - interval '1 minute'""",
            (user_id,),
        ).fetchone()
        if row and int(row["cnt"]) >= mutation_limit_per_minute:
            raise RateLimitError(
                f"Too many actions ({mutation_limit_per_minute}/min). Pause briefly and retry."
            )
    conn.execute(
        """INSERT INTO qh_control.workspace_rate_events (workspace_id, user_id, action)
           VALUES (%s, %s, %s)""",
        (workspace_id, user_id, action),
    )


def create_job(
    conn: Any,
    *,
    workspace_id: str,
    action: str,
    role_name: str,
    actor: str,
    job_id: str,
    request_hash: str,
) -> str:
    conn.execute(
        """INSERT INTO qh_control.workspace_jobs
               (job_id, workspace_id, action, role_name, actor, status, progress, result)
           VALUES (%s, %s, %s, %s, %s, 'queued', 'Queued', %s)
           ON CONFLICT (job_id) DO NOTHING""",
        (job_id, workspace_id, action, role_name, actor, Jsonb({"request_hash":request_hash})),
    )
    return job_id


def update_job(
    conn: Any,
    job_id: str,
    *,
    status: str,
    progress: str | None = None,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    conn.execute(
        """UPDATE qh_control.workspace_jobs
           SET status = %s,
               progress = COALESCE(%s, progress),
               result = COALESCE(%s, result),
               error = %s,
               updated_at = now()
           WHERE job_id = %s""",
        (status, progress, Jsonb(result) if result is not None else None, error, job_id),
    )


def get_job(conn: Any, workspace_id: str, job_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """SELECT job_id, workspace_id, action, role_name, status, progress, result, error, created_at, updated_at
           FROM qh_control.workspace_jobs
           WHERE job_id = %s AND workspace_id = %s""",
        (job_id, workspace_id),
    ).fetchone()
    if not row:
        return None
    return {
        "job_id": row["job_id"],
        "workspace_id": row["workspace_id"],
        "action": row["action"],
        "role_name": row["role_name"],
        "status": row["status"],
        "progress": row["progress"],
        "result": row["result"],
        "error": row["error"],
        "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
        "updated_at": row["updated_at"].isoformat() if row.get("updated_at") else None,
    }
