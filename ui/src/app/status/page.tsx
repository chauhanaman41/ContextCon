"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Activity, AlertCircle, CheckCircle2, RefreshCw } from "lucide-react";
import { formatDate } from "@/lib/format";
import { usePrefs } from "@/components/prefs-provider";

type Metrics = {
  last_sweep:string|null; jobs:number; failures:number; stalled:number; p95_seconds:number|null;
  calls:number; missing:number; tokens:number; unpriced:number; estimate_usd:string|null;
  plans:number; hourly_limit:number;
};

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
  const [usage,setUsage]=useState<Metrics|null>();
  const [busy, setBusy] = useState(false);

  async function probe() {
    setBusy(true);
    setUsage(undefined);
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
        if(d.is_owner && d.amp_reachable){
          try{
            const response=await fetch("/api/proxy/workspace/monitor?workspace_id="+encodeURIComponent(d.workspace_id),{cache:"no-store"});
            setUsage(response.ok?await response.json():null);
          }catch{setUsage(null)}
        }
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

  useEffect(() => {
    void probe();
    const timer=setInterval(()=>{if(!document.hidden)void probe()},60000);
    return ()=>clearInterval(timer);
  }, []);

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
        {usage===null&&<p role="alert">Workspace metrics unavailable. Refresh to retry.</p>}
        {usage&&<>
          <h3>Workspace activity over the last 24 hours</h3>
          <p>Owner view. Refreshes every minute while visible.</p>
          <ul className="qh-list">
            <li>Last chat retention check {usage.last_sweep?formatDate(usage.last_sweep,prefs.dateFormat,prefs.timeZone,true):"unconfirmed"}</li>
            <li>{usage.jobs} campaign jobs, {usage.failures} failed, {usage.stalled} open longer than 15 minutes</li>
            <li>95th percentile completion time {usage.p95_seconds==null?"unavailable":usage.p95_seconds.toFixed(1)+" seconds"}</li>
            <li>{usage.plans} of {usage.hourly_limit} plan requests used in the last hour</li>
            <li>{usage.calls} recorded model operations, {usage.tokens.toLocaleString()} reported tokens, {usage.missing} missing usage, {usage.unpriced} unpriced</li>
            <li>Estimated standard text cost {usage.estimate_usd==null?"unavailable":"USD "+usage.estimate_usd}</li>
          </ul>
          <small>Based on metered receipts and <a href="https://aistudio.google.com/docs/pricing">published rates</a>. Excludes unresolved calls, free allowances and cache discounts. Check provider billing for actual charges.</small>
          {(usage.failures>0||usage.stalled>0||usage.missing>0||usage.plans>=usage.hourly_limit)&&<p role="alert">Review failed jobs, missing receipts or hourly limits before retrying.</p>}
          <hr/>
        </>}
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
