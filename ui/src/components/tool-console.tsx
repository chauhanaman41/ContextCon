"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  CheckCircle2,
  CircleSlash,
  Database,
  FileCheck2,
  RefreshCw,
  RotateCcw,
  Scale,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import { Separator } from "@/components/ui/separator";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";

type HealthState = {
  qh_mode?: string;
  deployment_ready?: boolean;
  ready?: boolean;
  checks_complete?: boolean;
  distinct_keys?: boolean;
  model_configured?: boolean;
  model_base_url?: string | null;
  model_id?: string | null;
  issues?: string[];
  verified_checks?: Record<string, boolean>;
};

type BidRow = {
  segment: string;
  subject: string;
  body: string;
  applied_lessons: string[];
  bid_id: string;
  agent_id: string;
  offer_type: string;
  channel: string;
  expected_value: string | number;
  attention_cost: string | number;
  score: string | number;
  status: string | null;
  loss_reason: string | null;
};

const OUTCOME_CODES = [
  { code: "WON", variant: "success" as const, desc: "Positive net score within weekly budget" },
  { code: "LOST_SCORE_NOT_POSITIVE", variant: "outline" as const, desc: "Score <= 0; no value above cost" },
  { code: "LOST_BUDGET_EXHAUSTED", variant: "warning" as const, desc: "Exceeds remaining 2.0-unit budget" },
  { code: "LOST_TO_HIGHER_SCORE", variant: "outline" as const, desc: "Outranked by another eligible bid" },
  { code: "BLOCKED_UNGROUNDED", variant: "destructive" as const, desc: "Declared claim failed verification" },
  { code: "BLOCKED_POLICY", variant: "info" as const, desc: "Open P1/P2 ticket, opt-out, or lesson veto" },
  { code: "BLOCKED_OWNERSHIP", variant: "warning" as const, desc: "Partner-owned account policy check" },
  { code: "BLOCKED_HOLDOUT", variant: "outline" as const, desc: "Sealed HMAC holdout account" },
  { code: "BYPASS_SERVICE_EXEMPT", variant: "info" as const, desc: "Allowlisted service notice" },
  { code: "FAIL_CLOSED", variant: "destructive" as const, desc: "800 ms guard timeout or read error" },
];

const REJECTION_REASONS = [
  { code: "confounded_data", effect: "Analyst must stratify by named confounder next run" },
  { code: "off_brand", effect: "Named brand rule added to analyst context" },
  { code: "too_aggressive", effect: "Candidate priority lowered in next proposal list" },
  { code: "stale_context", effect: "Analyst must query data newer than source window" },
];

const AGENT_MATRIX = [
  { actor: "promo_agent", brand: "Viewer", raw: "Denied (403)", ops: "Viewer (via adapter)", db: "None" },
  { actor: "onboarding_agent", brand: "Viewer", raw: "Denied (403)", ops: "Viewer (via adapter)", db: "None" },
  { actor: "winback_agent", brand: "Viewer", raw: "Denied (403)", ops: "Viewer (via adapter)", db: "None" },
  { actor: "support_nurture_agent", brand: "Viewer", raw: "Denied (403)", ops: "Viewer (via adapter)", db: "None" },
  { actor: "analyst_agent", brand: "Viewer", raw: "Denied (403)", ops: "Viewer (via adapter)", db: "analyst_ro (treatment_analysis)" },
  { actor: "Arbiter / Guard / Hydrator", brand: "None", raw: "None", ops: "Trace-verified reads", db: "app_rw / guard_ro / hydrator_ro" },
  { actor: "Owner Bootstrap / Gate", brand: "Owner", raw: "Owner", ops: "Owner (promote)", db: "app_rw / measurement_ro" },
];

const STEPPER = [
  "1. Seed",
  "2. Cycle 1 Plan",
  "3. Guard & Dispatch",
  "4. Human Gate",
  "5. Cycle 2 ON/OFF",
  "6. Revoke & Forget",
];

function badgeVariantForStatus(status: string | null) {
  const found = OUTCOME_CODES.find((c) => c.code === status);
  return found ? found.variant : "outline";
}

function AttentionRing({ remaining, limit }: { remaining: number | null; limit: number }) {
  const radius = 56;
  const circumference = 2 * Math.PI * radius;
  const value = remaining === null ? 0 : Math.max(0, Math.min(limit, remaining));
  const pct = limit > 0 ? value / limit : 0;
  const dashOffset = circumference * (1 - pct);

  return (
    <div className="flex flex-col items-center justify-center py-4">
      <svg width="144" height="144" viewBox="0 0 144 144" aria-label="Weekly attention budget gauge">
        <circle
          cx="72"
          cy="72"
          r={radius}
          fill="none"
          stroke="hsl(var(--secondary))"
          strokeWidth="12"
        />
        <circle
          cx="72"
          cy="72"
          r={radius}
          fill="none"
          stroke="hsl(var(--primary))"
          strokeWidth="12"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={dashOffset}
          transform="rotate(-90 72 72)"
        />
        <text
          x="72"
          y="68"
          textAnchor="middle"
          className="fill-foreground text-xl font-semibold"
        >
          {remaining === null ? "—" : value.toFixed(1)}
        </text>
        <text
          x="72"
          y="88"
          textAnchor="middle"
          className="fill-muted-foreground text-[11px]"
        >
          of {limit.toFixed(1)} units
        </text>
      </svg>
      <p className="text-xs text-muted-foreground">
        {remaining === null
          ? "No live run loaded"
          : "Rolling 7-day marketing budget remaining"}
      </p>
    </div>
  );
}

export function ToolConsole() {
  const [health, setHealth] = useState<HealthState | null>(null);
  const [healthStatus, setHealthStatus] = useState<number | null>(null);
  const [loadingHealth, setLoadingHealth] = useState(false);
  const [readOnlyReplay, setReadOnlyReplay] = useState(false);

  const [runId, setRunId] = useState("");
  const [customerId, setCustomerId] = useState("C-001");
  const [bids, setBids] = useState<BidRow[]>([]);
  const [selectedBid, setSelectedBid] = useState<BidRow | null>(null);
  const [customerBudget, setCustomerBudget] = useState<number | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  // Revocation & forget form states
  const [revokeHash, setRevokeHash] = useState("");
  const [revokeReason, setRevokeReason] = useState("");
  const [forgetId, setForgetId] = useState("");
  const [forgetReason, setForgetReason] = useState("");
  const [selectedRejection, setSelectedRejection] = useState("confounded_data");

  // Open-input local validators (Option A — functional even before live Meko checks)
  const [templateInput, setTemplateInput] = useState("Hi {{first_name}} at {{company_name}}");
  const [templateResult, setTemplateResult] = useState<{ valid: boolean; error?: string } | null>(null);
  const [csvInput, setCsvInput] = useState(
    "customer_id,company_name,plan_tier,tenure_days,onboarding_pct,weekly_active_days,preferred_channel,opted_in_marketing,owner_type\nU-101,Example Co,growth,45,60,2,email,true,direct"
  );
  const [csvResult, setCsvResult] = useState<{ ok: boolean; text: string } | null>(null);

  const refreshHealth = useCallback(async () => {
    setLoadingHealth(true);
    try {
      const res = await fetch("/api/proxy/health", { cache: "no-store" });
      setHealthStatus(res.status);
      const data = await res.json();
      setHealth(data);
    } catch {
      setHealthStatus(503);
      setHealth({ deployment_ready: false, issues: ["Control proxy or FastAPI backend unavailable"] });
    } finally {
      setLoadingHealth(false);
    }
  }, []);

  useEffect(() => {
    void refreshHealth();
  }, [refreshHealth]);

  const [history, setHistory] = useState("");
  const [outcome, setOutcome] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [experiment, setExperiment] = useState("exp-frozen-v2");
  const [seed, setSeed] = useState("101");
  const [lesson, setLesson] = useState<{lesson_id:string; status:string; support_count:number; rule:object; ruled_out:string; source_artifact_hashes:string[]} | null>(null);
  const [comparison, setComparison] = useState<{governance?:Record<string,number|string>;children?:Record<string,string>;rates?:Record<string,Record<string,number>>;applied?:number;changed?:number;status?:string} | null>(null);
  const mutationsEnabled = Boolean(health?.deployment_ready) && !readOnlyReplay && !busy;
  const runPath = "runs/" + encodeURIComponent(runId.trim());
  const canReview = mutationsEnabled && lesson?.status === "proposed";

  async function request(path:string, payload?:object) {
    if (payload && !mutationsEnabled) return;
    setBusy(true);
    setActionMsg("Working…");
    try {
      const res = await fetch("/api/proxy/" + path, payload ? {
        method:"POST", headers:{"Content-Type":"application/json","Idempotency-Key":crypto.randomUUID()},
        body:JSON.stringify(payload)
      } : {cache:"no-store"});
      const result = await res.json();
      if (!res.ok) {
        const msg = typeof result.detail === "string"
          ? result.detail
          : (result.detail?.message || JSON.stringify(result.detail ?? result));
        throw new Error(msg);
      }
      if (path.endsWith("/history")) setHistory(JSON.stringify(result,null,2));
      if (path === "runs") { setHistory(""); setOutcome(""); setRunId(result.run_id); setBids([]); setLesson(null); setComparison(null); }
      if (path.endsWith("/dispatch")) setOutcome(
        String(result.dispatched)+" simulated deliveries · "+Object.entries(result.segments ?? {}).map(([name,n])=>name+" "+n).join(" · ")
      );
      if (path.endsWith("/plan") || path.endsWith("/dispatch")) await loadRunBids();
      if (path.endsWith("/metrics") || path.endsWith("/compare")) setComparison(result);
      if (path.endsWith("/lessons")) setLesson(result.lessons[0] ?? null);
      if (path.endsWith("/analyze") || path.endsWith("/review") || path === "revoke") {
        const next = await fetch("/api/proxy/"+runPath+"/lessons",{cache:"no-store"});
        if (next.ok) setLesson((await next.json()).lessons[0] ?? null);
      }
      if (path === "forget") { setBids([]); setLesson(null); setComparison(null); }
      setActionMsg(path+" completed"+(path==="forget" ? " · "+result.affected_scenarios+" scenarios invalidated" : "")+(result.run_id ? " · "+result.run_id : ""));
    } catch(error) { setActionMsg(String(error)); }
    finally { setBusy(false); }
  }

  async function loadRunBids() {
    if (!runId.trim()) return;
    const res = await fetch(`/api/proxy/runs/${encodeURIComponent(runId.trim())}/bids`);
    const body = await res.json();
    if (!res.ok) {
      setActionMsg(`HTTP ${res.status}: ${JSON.stringify(body.detail ?? body)}`);
      setBids([]);
      return;
    }
    setBids(body.bids || []);
    setActionMsg(`Loaded ${body.count ?? 0} bids for ${runId.trim()}.`);
  }

  async function loadCustomerBudget() {
    if (!runId.trim() || !customerId.trim()) return;
    const res = await fetch(
      `/api/proxy/runs/${encodeURIComponent(runId.trim())}/customers/${encodeURIComponent(customerId.trim())}`
    );
    const body = await res.json();
    if (!res.ok) {
      setActionMsg(`HTTP ${res.status}: ${JSON.stringify(body.detail ?? body)}`);
      setCustomerBudget(null);
      return;
    }
    setCustomerBudget(Number(body.remaining_weekly_budget));
    setActionMsg(`Loaded rolling 7-day budget for ${customerId.trim()}.`);
  }

  async function runTemplateCheck() {
    const res = await fetch("/api/proxy/inputs/validate-template", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ template: templateInput }),
    });
    const body = await res.json();
    if (!res.ok) {
      setTemplateResult({ valid: false, error: body.detail || `HTTP ${res.status}` });
      return;
    }
    setTemplateResult(body);
  }

  async function runCsvCheck() {
    const res = await fetch("/api/proxy/inputs/validate-csv", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ csv_text: csvInput }),
    });
    const body = await res.json();
    if (!res.ok) {
      setCsvResult({ ok: false, text: typeof body.detail === "string" ? body.detail : `HTTP ${res.status}` });
      return;
    }
    setCsvResult({ ok: true, text: `Valid CSV: ${body.row_count} row(s). ${body.note}` });
  }

  const checkEntries = Array.from({ length: 10 }, (_, idx) => {
    const id = `SPK-${String(idx + 1).padStart(2, "0")}`;
    return { id, passed: Boolean(health?.verified_checks?.[id]) };
  });
  const passedCount = checkEntries.filter((c) => c.passed).length;

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6">
      {/* Persistent control bar */}
      <Card>
        <CardContent className="flex flex-col gap-4 p-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={health?.deployment_ready ? "success" : "warning"}>
              {health?.deployment_ready ? "Meko Cloud Ready" : `Blocked (${healthStatus ?? "…"})`}
            </Badge>
            <Badge variant={health?.checks_complete ? "success" : "outline"} className="font-mono">
              Checks: {passedCount}/10
            </Badge>
            <Badge variant="outline">
              <Database className="mr-1 h-3 w-3" />
              AMP: {health?.ready ? "Configured" : "Pending"}
            </Badge>
            <Badge variant="outline">
              <Activity className="mr-1 h-3 w-3" />
              Mode: {health?.qh_mode ?? "meko_cloud"}
            </Badge>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant={readOnlyReplay ? "secondary" : "outline"}
              size="sm"
              onClick={() => setReadOnlyReplay((v) => !v)}
            >
              <RotateCcw className="h-3.5 w-3.5" />
              {readOnlyReplay ? "Read-Only Inspection: ON" : "Read-Only Inspection: OFF"}
            </Button>
            <Button variant="outline" size="sm" onClick={() => void refreshHealth()} disabled={loadingHealth}>
              <RefreshCw className={`h-3.5 w-3.5 ${loadingHealth ? "animate-spin" : ""}`} />
              Refresh Readiness
            </Button>
          </div>
        </CardContent>
        <Separator />
        <div className="flex flex-wrap items-center gap-2 px-4 py-2.5 text-[11px] text-muted-foreground">
          {STEPPER.map((label, idx) => (
            <span key={label} className="flex items-center gap-2">
              <span className="rounded bg-muted px-2 py-0.5 font-medium text-foreground/80">
                {label}
              </span>
              {idx < STEPPER.length - 1 ? <span>→</span> : null}
            </span>
          ))}
        </div>
      </Card>

      {!health?.deployment_ready && (
        <Alert variant="warning">
          <div className="flex items-start gap-2.5">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <AlertTitle>Campaign controls disabled — Meko Cloud readiness checks incomplete</AlertTitle>
              <AlertDescription className="mt-1 space-y-1">
                <p>
                  No local campaign fallback exists and no mock metrics are shown. Complete
                  SPK-01 through SPK-10 on Meko Cloud to unlock run creation, dispatch, and review.
                </p>
                {health?.issues && health.issues.length > 0 ? (
                  <p className="font-mono text-[11px]">
                    Pending prerequisites: {health.issues.length} item(s). Open Governance Proof tab for details.
                  </p>
                ) : null}
              </AlertDescription>
            </div>
          </div>
        </Alert>
      )}

      {actionMsg ? (
        <Alert>
          <AlertDescription className="font-mono text-[11px]">{actionMsg}</AlertDescription>
        </Alert>
      ) : null}

      {/* Six-tab operational console */}
      <div className="flex flex-wrap items-center gap-2">
        <Input aria-label="Experiment" className="w-44" value={experiment} onChange={e=>setExperiment(e.target.value)}/>
        <Input aria-label="Seed" type="number" className="w-24" value={seed} onChange={e=>setSeed(e.target.value)}/>
        <Button disabled={!mutationsEnabled} onClick={()=>void request("runs",{experiment_id:experiment,seed:Number(seed)})}>Open seeded campaign</Button>
        <span className="font-mono text-xs">{busy ? "Processing…" : runId}</span>
      </div>
      {readOnlyReplay && <div className="space-y-3">
        <Button disabled={!runId || busy} onClick={()=>void request(runPath+"/history")}>Verify and inspect Meko history</Button>
        {history && <pre className="max-h-96 overflow-auto rounded border p-3 text-xs">{history}</pre>}
      </div>}
      {outcome && <p className="text-sm" role="status">{outcome}</p>}
      <Tabs defaultValue="arbitration" className="w-full min-w-0">
        <TabsList className="flex w-full flex-wrap justify-start gap-1">
          <TabsTrigger value="arbitration">1. Arbitration Board</TabsTrigger>
          <TabsTrigger value="attention">2. Attention Ring</TabsTrigger>
          <TabsTrigger value="gate">3. Human Gate &amp; Analyst</TabsTrigger>
          <TabsTrigger value="eval">4. Evaluation (E1–E4)</TabsTrigger>
          <TabsTrigger value="governance">5. Governance Proof</TabsTrigger>
          <TabsTrigger value="revocation">6. Revocation &amp; Forget</TabsTrigger>
        </TabsList>

        {/* Tab 1: Arbitration Board */}
        <TabsContent value="arbitration" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Scale className="h-4 w-4 text-primary" />
                Arbitration Board
              </CardTitle>
              <CardDescription>
                Deterministic ranking: Score = expected_value − attention_cost &gt; 0, ties by higher expected_value then lower bid_id.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex flex-wrap items-end gap-3">
                <div className="space-y-1">
                  <Label htmlFor="run-id-input">Run ID</Label>
                  <Input
                    id="run-id-input"
                    value={runId}
                    onChange={(e) => {setRunId(e.target.value);setHistory("");setOutcome("");setLesson(null);setComparison(null);setBids([])}}
                    placeholder="e.g. run-exp-101-c1"
                    className="w-60"
                  />
                </div>
                <Button variant="outline" size="sm" onClick={() => void loadRunBids()} disabled={!runId.trim()}>
                  Load Bids
                </Button>
                <Button size="sm" disabled={!mutationsEnabled || !runId} onClick={()=>void request(runPath+"/plan",{})}>
                  Execute Plan
                </Button>
                <Button size="sm" variant="secondary" disabled={!mutationsEnabled || !runId} onClick={()=>void request(runPath+"/dispatch",{})}>
                  Dispatch Winners
                </Button>
              </div>

              <div className="flex flex-wrap gap-1.5">
                {OUTCOME_CODES.map((item) => (
                  <Badge key={item.code} variant={item.variant} className="font-mono text-[10px]">
                    {item.code}
                  </Badge>
                ))}
              </div>

              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Segment / bid</TableHead>
                    <TableHead>Agent</TableHead>
                    <TableHead>Channel</TableHead>
                    <TableHead>Expected Value</TableHead>
                    <TableHead>Cost</TableHead>
                    <TableHead>Score</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Inspect</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {bids.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={8} className="py-8 text-center text-muted-foreground">
                        No live bids loaded. Connect Meko Cloud and execute a run to populate decisions.
                      </TableCell>
                    </TableRow>
                  ) : (
                    bids.map((b) => (
                      <TableRow key={b.bid_id}>
                        <TableCell className="font-mono">{b.segment}<br/>{b.bid_id.slice(0, 14)}</TableCell>
                        <TableCell>{b.agent_id}</TableCell>
                        <TableCell>{b.channel}</TableCell>
                        <TableCell>{b.expected_value}</TableCell>
                        <TableCell>{b.attention_cost}</TableCell>
                        <TableCell className="font-medium">{b.score}</TableCell>
                        <TableCell>
                          <Badge variant={badgeVariantForStatus(b.status)} className="font-mono text-[10px]">
                            {b.status ?? "PENDING"}
                          </Badge>
                        </TableCell>
                        <TableCell>
                          <Button variant="ghost" size="sm" onClick={() => setSelectedBid(b)}>
                            Reason
                          </Button>
                        </TableCell>
                      </TableRow>
                    ))
                  )}
                </TableBody>
              </Table>
            </CardContent>
          </Card>

          <Dialog open={selectedBid !== null} onOpenChange={(o) => !o && setSelectedBid(null)}>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>Decision Trace Inspector</DialogTitle>
              </DialogHeader>
              {selectedBid ? (
                <div className="space-y-3 text-xs">
                  <div className="font-mono text-muted-foreground">{selectedBid.bid_id}</div>
                  <strong>{selectedBid.segment} · {selectedBid.channel}</strong>
                  <p>{selectedBid.subject}</p><p>{selectedBid.body}</p>
                  <p>Lessons applied — {selectedBid.applied_lessons.join(", ") || "None"}</p>
                  <div>
                    <Badge variant={badgeVariantForStatus(selectedBid.status)}>
                      {selectedBid.status ?? "PENDING"}
                    </Badge>
                  </div>
                  <p className="rounded-md border bg-muted/50 p-3 leading-5">
                    {selectedBid.loss_reason ?? "No templated reason recorded yet."}
                  </p>
                </div>
              ) : null}
            </DialogContent>
          </Dialog>
        </TabsContent>

        {/* Tab 2: Customer Attention Ring */}
        <TabsContent value="attention">
          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Customer Attention Ring</CardTitle>
                <CardDescription>
                  Rolling 7-day marketing budget (email 1.0, in_app_badge 0.5, sms_push 2.0). Service messages bypass budget.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex flex-wrap items-end gap-2">
                  <div className="space-y-1">
                    <Label htmlFor="cust-lookup">Customer ID</Label>
                    <Input
                      id="cust-lookup"
                      value={customerId}
                      onChange={(e) => setCustomerId(e.target.value)}
                      className="w-36"
                    />
                  </div>
                  <Button variant="outline" size="sm" onClick={() => void loadCustomerBudget()} disabled={!runId.trim()}>
                    Inspect Budget
                  </Button>
                </div>
                <AttentionRing remaining={customerBudget} limit={2.0} />
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Channel Cost Schedule</CardTitle>
                <CardDescription>Server-derived costs enforced before ranking; agent overrides are rejected.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {[
                  { ch: "in_app_badge", cost: "0.5 units", pct: 25 },
                  { ch: "email", cost: "1.0 units", pct: 50 },
                  { ch: "sms_push", cost: "2.0 units", pct: 100 },
                ].map((row) => (
                  <div key={row.ch} className="space-y-1.5">
                    <div className="flex justify-between text-xs">
                      <span className="font-mono">{row.ch}</span>
                      <span className="text-muted-foreground">{row.cost}</span>
                    </div>
                    <Progress value={row.pct} />
                  </div>
                ))}
                <Separator className="my-3" />
                <p className="text-xs text-muted-foreground">
                  Service templates (`password_reset`, `ticket_reply`, `security_alert`) log as{" "}
                  <code className="font-mono">BYPASS_SERVICE_EXEMPT</code> and consume 0.0 units.
                </p>
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        {/* Tab 3: Human Gate & SQL Analyst */}
        <TabsContent value="gate" className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Analyst Stratified View</CardTitle>
              <CardDescription>
                `analyst_ro` reads `treatment_analysis` only — never PII, raw tickets, or holdout outcomes.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Button disabled={!mutationsEnabled || !runId} onClick={()=>void request(runPath+"/analyze",{})}>Analyze outcomes</Button>
              <Button variant="outline" disabled={!runId || busy} onClick={()=>void request(runPath+"/lessons")}>Load lesson</Button>
              <pre className="whitespace-pre-wrap break-all text-xs">{JSON.stringify(lesson,null,2)}</pre>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Human Promotion Gate</CardTitle>
              <CardDescription>
                Approval authorizes promotion of the displayed rule into team-visible Meko knowledge during comparison. This moves the rule out of private memory.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                {REJECTION_REASONS.map((r) => (
                  <label
                    key={r.code}
                    className="flex cursor-pointer items-start gap-2 rounded-md border p-2.5 text-xs hover:bg-muted/40"
                  >
                    <input
                      type="radio"
                      name="rejection_reason"
                      checked={selectedRejection === r.code}
                      onChange={() => setSelectedRejection(r.code)}
                      className="mt-0.5"
                    />
                    <span>
                      <strong className="font-mono">{r.code}</strong>
                      <span className="block text-muted-foreground">{r.effect}</span>
                    </span>
                  </label>
                ))}
              </div>
              <div className="flex gap-2">
                <Button size="sm" disabled={!canReview} onClick={()=>void request("lessons/"+lesson?.lesson_id+"/review",{run_id:runId,decision:"approve"})}>
                  Approve &amp; Queue Promotion
                </Button>
                <Button size="sm" variant="destructive" disabled={!canReview} onClick={()=>void request("lessons/"+lesson?.lesson_id+"/review",{run_id:runId,decision:"reject",rejection_reason:selectedRejection})}>
                  Reject ({selectedRejection})
                </Button>
              </div>
              <p className="text-[11px] text-muted-foreground">
                {lesson?.status ?? "Load the first cycle lesson to review it."}
              </p>
            </CardContent>
          </Card>
        </TabsContent>

        {/* Tab 4: Two-Column Evaluation Board */}
        <TabsContent value="eval">
          <Card><CardHeader><CardTitle>Cycle 2 · Simulated outcomes</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            <Button disabled={!mutationsEnabled || !runId} onClick={()=>void request(runPath+"/compare",{})}>Run both arms</Button>
            <Button variant="outline" disabled={!runId || busy} onClick={()=>void request(runPath+"/metrics")}>Load results</Button>
            {comparison?.rates ? <>
              {comparison.governance && <Table><TableHeader><TableRow><TableHead>Governance measure</TableHead><TableHead>Value</TableHead></TableRow></TableHeader>
                <TableBody>{Object.entries(comparison.governance).map(([name,value])=>
                  <TableRow key={name}><TableCell>{name.replaceAll("_"," ")}</TableCell>
                    <TableCell>{typeof value==="number" ? value.toFixed(4) : value}</TableCell></TableRow>)}</TableBody></Table>}
              <p>{comparison.applied} bids applied a lesson · {comparison.changed} changed channel or decision compared with OFF.</p>
              <div className="grid gap-3 md:grid-cols-2">{["off","on"].map(arm=><div className="rounded border p-4" key={arm}>
                <strong>Memory {arm.toUpperCase()}</strong>
                <p>Treatment { (100*comparison.rates![arm].treatment).toFixed(2)}%</p>
                <p>Holdout { (100*comparison.rates![arm].holdout).toFixed(2)}%</p>
                <code className="break-all">{comparison.children?.[arm]}</code>
              </div>)}</div>
            </> : <p>{comparison?.status ?? "Review Cycle 1 and run the comparison to see results."}</p>}
          </CardContent></Card>
        </TabsContent>

        {/* Tab 5: Governance Proof Console */}
        <TabsContent value="governance" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-primary" />
                Agent × Datapack × Postgres Permission Matrix
              </CardTitle>
            </CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Actor</TableHead>
                    <TableHead>brand-playbooks-dp</TableHead>
                    <TableHead>raw-tickets-dp</TableHead>
                    <TableHead>campaign-ops-dp</TableHead>
                    <TableHead>AMP Postgres</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {AGENT_MATRIX.map((row) => (
                    <TableRow key={row.actor}>
                      <TableCell className="font-mono font-medium">{row.actor}</TableCell>
                      <TableCell>{row.brand}</TableCell>
                      <TableCell>
                        <Badge variant={row.raw.includes("403") ? "destructive" : "outline"} className="text-[10px]">
                          {row.raw}
                        </Badge>
                      </TableCell>
                      <TableCell>{row.ops}</TableCell>
                      <TableCell className="font-mono">{row.db}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Deployment Checks (SPK-01 to SPK-10)</CardTitle>
              <CardDescription>
                Real check states only — never synthesized. Run `scripts/day0_spike.py --confirm-live` after confirming MCP access.
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
              {checkEntries.map((c) => (
                <div key={c.id} className="flex items-center justify-between rounded-md border px-3 py-2 text-xs">
                  <span className="font-mono font-medium">{c.id}</span>
                  {c.passed ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  ) : (
                    <CircleSlash className="h-4 w-4 text-muted-foreground" />
                  )}
                </div>
              ))}
            </CardContent>
          </Card>

          {/* Local open-input validators (Option A) */}
          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <FileCheck2 className="h-4 w-4 text-primary" />
                  Live Placeholder Whitelist Check
                </CardTitle>
                <CardDescription>
                  Permits only {"{{first_name}}"} and {"{{company_name}}"}. Rejects stray braces and other tokens.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <Textarea value={templateInput} onChange={(e) => setTemplateInput(e.target.value)} />
                <Button variant="outline" size="sm" onClick={() => void runTemplateCheck()}>
                  Validate Template
                </Button>
                {templateResult ? (
                  <Alert variant={templateResult.valid ? "success" : "destructive"}>
                    <AlertDescription className="flex items-center gap-2">
                      {templateResult.valid ? (
                        <><CheckCircle2 className="h-4 w-4" /> Template valid.</>
                      ) : (
                        <><XCircle className="h-4 w-4" /> {templateResult.error}</>
                      )}
                    </AlertDescription>
                  </Alert>
                ) : null}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Open-Input Customer CSV Validator</CardTitle>
                <CardDescription>
                  Bring your own customer dataset for validation without locking to a preset cohort.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <Textarea value={csvInput} onChange={(e) => setCsvInput(e.target.value)} className="font-mono text-xs" />
                <Button variant="outline" size="sm" onClick={() => void runCsvCheck()}>
                  Validate CSV
                </Button>
                {csvResult ? (
                  <Alert variant={csvResult.ok ? "success" : "destructive"}>
                    <AlertDescription>{csvResult.text}</AlertDescription>
                  </Alert>
                ) : null}
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        {/* Tab 6: Revocation & Forget */}
        <TabsContent value="revocation" className="grid gap-4 md:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>One-Hop Lineage Revocation</CardTitle>
              <CardDescription>
                `revoke(source_hash)` demotes direct dependent lessons in AMP Postgres. Status: removed from agent retrieval.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="space-y-1">
                <Label htmlFor="rev-hash">Source Hash</Label>
                <Input id="rev-hash" value={revokeHash} onChange={(e) => setRevokeHash(e.target.value)} placeholder="SHA-256 source hash" />
              </div>
              <div className="space-y-1">
                <Label htmlFor="rev-reason">Reason</Label>
                <Input id="rev-reason" value={revokeReason} onChange={(e) => setRevokeReason(e.target.value)} placeholder="upstream_correction" />
              </div>
              <Button variant="destructive" size="sm" disabled={!mutationsEnabled || !runId} onClick={()=>void request("revoke",{run_id:runId,source_hash:revokeHash,reason:revokeReason})}>
                Revoke Source Hash
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Customer Forget</CardTitle>
              <CardDescription>
                Removes the customer across all AMP scenarios, prunes support sets, writes opaque tombstone, and demotes lessons below k=5.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="space-y-1">
                <Label htmlFor="forget-cid">Customer ID</Label>
                <Input id="forget-cid" value={forgetId} onChange={(e) => setForgetId(e.target.value)} placeholder="C-001" />
              </div>
              <div className="space-y-1">
                <Label htmlFor="forget-reason">Reason</Label>
                <Input id="forget-reason" value={forgetReason} onChange={(e) => setForgetReason(e.target.value)} placeholder="operator_request" />
              </div>
              <Button variant="destructive" size="sm" disabled={!mutationsEnabled || !runId} onClick={()=>{if(window.confirm("Remove this customer from every seed, baseline and sweep? This invalidates all affected campaigns.")) void request("forget",{run_id:runId,customer_id:forgetId,reason:forgetReason})}}>
                Execute Forget
              </Button>
              <p className="text-[11px] text-muted-foreground">
                Wording policy: removed from agent retrieval. Does not claim remote physical erasure or training-data removal.
              </p>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
