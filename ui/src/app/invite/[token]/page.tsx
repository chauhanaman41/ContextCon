"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { AlertCircle, ArrowRight, CheckCircle2 } from "lucide-react";
import { Valley } from "@/components/valley";
import { Wordmark } from "@/components/site-nav";

export default function InviteAcceptPage() {
  const params = useParams<{ token: string }>();
  const router = useRouter();
  const token = String(params?.token || "");
  const [state, setState] = useState<"idle" | "working" | "done" | "error">("idle");
  const [message, setMessage] = useState("");
  const [roles, setRoles] = useState<string[]>([]);

  async function accept() {
    setState("working");
    setMessage("");
    try {
      const res = await fetch("/api/proxy/workspace/invites/accept", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": crypto.randomUUID(),
        },
        body: JSON.stringify({ token }),
      });
      const data = await res.json();
      if (!res.ok) {
        setState("error");
        setMessage(typeof data.detail === "string" ? data.detail : "Could not accept invitation.");
        return;
      }
      setRoles(Array.isArray(data.roles) ? data.roles : []);
      setState("done");
      if (data.workspace_id) {
        sessionStorage.setItem("qh-workspace-id", data.workspace_id);
      }
    } catch {
      setState("error");
      setMessage("Unable to reach the workspace backend. Please try again.");
    }
  }

  useEffect(() => {
    if (!token || token.length < 16) {
      setState("error");
      setMessage("This invitation link is incomplete or expired. Ask your workspace owner to resend a new link.");
    }
  }, [token]);

  return (
    <div className="welcome">
      <aside className="welcomeArt">
        <Valley />
        <Wordmark />
        <h1>
          Join your
          <br />
          <em>Quiet Hours</em>
          <br />
          workspace.
        </h1>
      </aside>
      <div className="authPanel doc-fade-in">
        <nav aria-label="Breadcrumb" className="qh-breadcrumb">
          <Link href="/">Home</Link> / <b>Team invitation</b>
        </nav>
        <div className="kicker">TEAM INVITATION</div>
        <h1>Accept workspace invite</h1>
        {state === "done" ? (
          <div className="statusBanner ok" role="status">
            <div className="statusHead">
              <CheckCircle2 size={16} />
              <b>You joined the workspace</b>
            </div>
            <small>Granted roles: {roles.length ? roles.join(", ") : "assigned roles"}.</small>
            <div style={{ marginTop: 12 }}>
              <button type="button" className="pill" onClick={() => router.push("/tool")}>
                Open workspace <ArrowRight size={16} />
              </button>
            </div>
          </div>
        ) : (
          <>
            <p>Accepting this one-time link grants you the roles assigned by the workspace owner.</p>
            {state === "error" && (
              <div className="statusBanner warn" role="alert">
                <div className="statusHead">
                  <AlertCircle size={16} />
                  <b>Invitation unavailable</b>
                </div>
                <small>{message} If this link expired, ask your workspace owner to click “Resend new link” in Team &amp; invites.</small>
              </div>
            )}
            <div className="inlineActions">
              <button
                type="button"
                className="pill"
                disabled={state === "working" || !token || token.length < 16}
                onClick={() => void accept()}
              >
                {state === "working" ? "Accepting…" : "Accept invitation"} <ArrowRight size={16} />
              </button>
              <Link href="/tool" className="quietLink">Go to my workspace</Link>
              <Link href="/" className="quietLink">Home</Link>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
