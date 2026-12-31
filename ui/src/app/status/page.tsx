"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Activity, AlertCircle, CheckCircle2, RefreshCw } from "lucide-react";
import { formatDate } from "@/lib/format";
import { usePrefs } from "@/components/prefs-provider";

type CheckResult = {
  backendOk: boolean;
  latencyMs: number | null;
  detail: string;
  checkedAt: string;
  ampReachable?: boolean | null;
  specialistKeys?: boolean | null;
};

export default function StatusPage() {
  const { prefs, openHelp } = usePrefs();
  const [res, setRes] = useState<CheckResult | null>(null);
  const [busy, setBusy] = useState(false);

  async function probe() {
    setBusy(true);
    const t0 = performance.now();
    try {
      const r = await fetch("/api/proxy/workspace/status", { cache: "no-store" });
      const latencyMs = Math.round(performance.now() - t0);
      if (r.status === 401) {
        setRes({
          backendOk: true,
          latencyMs,
          detail: "Proxy & authentication are responding normally. Sign in to check your personal AMP workspace connection.",
          checkedAt: new Date().toISOString(),
        });
      } else if (r.ok) {
        const d = await r.json();
        setRes({
          backendOk: true,
          latencyMs,
          detail: d.amp_reachable ? "Backend API, AMP PostgreSQL and workspace service are healthy." : (d.amp_error || "Backend responded, but AMP database is unreachable."),
          checkedAt: new Date().toISOString(),
          ampReachable: d.amp_reachable,
          specialistKeys: d.specialist_keys_configured,
        });
      } else {
        setRes({
          backendOk: false,
          latencyMs,
          detail: `Service responded with status ${r.status}. Try again shortly.`,
          checkedAt: new Date().toISOString(),
        });
      }
    } catch {
      setRes({
        backendOk: false,
        latencyMs: null,
        detail: "Unable to reach the status endpoint. Check your internet connection.",
        checkedAt: new Date().toISOString(),
      });
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => { void probe(); }, []);

  return (
    <section className="wrap chapter product doc-fade-in">
      <nav aria-label="Breadcrumb" className="qh-breadcrumb">
        <Link href="/">Home</Link> / <b>Service status</b>
      </nav>
      <div className="sectionTitle" style={{ flexWrap: "wrap" }}>
        <div>
          <span className="kicker"><Activity size={13} /> LIVE HEALTH</span>
          <h2>Service <em>status.</em></h2>
          <p>Real-time check against the Quiet Hours backend proxy and database configuration.</p>
        </div>
        <button type="button" className="pill" disabled={busy} onClick={() => void probe()}>
          <RefreshCw size={15} className={busy ? "animate-spin" : ""} /> Refresh status
        </button>
      </div>

      <div className="evidenceGrid" style={{ marginTop: 20 }}>
        <article className="panel" style={{ margin: 0 }}>
          <div className="statusHead">
            {res?.backendOk ? <CheckCircle2 size={18} color="#195849" /> : <AlertCircle size={18} color="#8a4f1b" />}
            <h3>{res ? (res.backendOk ? "Web app & proxy operational" : "Connection issue detected") : "Checking services…"}</h3>
          </div>
          <p>{res?.detail || "Sending a lightweight health request…"}</p>
          <small>
            {res?.latencyMs != null && `Response time: ${res.latencyMs} ms · `}
            {res?.checkedAt && `Last checked: ${formatDate(res.checkedAt, prefs.dateFormat, prefs.timeZone, true)}`}
          </small>
        </article>

        <article className="panel" style={{ margin: 0 }}>
          <h3>Component checklist</h3>
          <ul className="qh-list">
            <li><b>Web interface (Vercel):</b> Operational (this page loaded cleanly)</li>
            <li><b>API proxy &amp; auth:</b> {res ? (res.backendOk ? "Operational" : "Unavailable") : "Checking…"}</li>
            <li><b>AMP PostgreSQL:</b> {res?.ampReachable === true ? "Connected" : res?.ampReachable === false ? "Unreachable" : "Sign in to verify"}</li>
            <li><b>Meko specialist keys:</b> {res?.specialistKeys === true ? "Configured" : res?.specialistKeys === false ? "Missing key" : "Sign in to verify"}</li>
          </ul>
        </article>
      </div>

      <article className="panel" style={{ marginTop: 20 }}>
        <h3>Browser compatibility &amp; maintenance</h3>
        <p>Supported browsers: current versions of Chrome, Edge, Firefox and Safari (desktop and mobile). Older browsers may fall back to standard fonts and reduced visual effects.</p>
        <p>Scheduled updates: Render Free sleeps after idle periods; the first request after a quiet period may take 30–60 seconds to wake up.</p>
        <div className="chipRow">
          <button type="button" className="chipBtn" onClick={() => openHelp("support")}>Report slowness or outage</button>
          <Link href="/practice" className="chipBtn">Open offline-safe Practice mode</Link>
        </div>
      </article>
    </section>
  );
}
