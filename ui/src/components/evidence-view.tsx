"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight, BarChart3, Download, Printer, RotateCcw, Table2 } from "lucide-react";
import { exportRowsCsv, exportRowsExcel, formatNumber } from "@/lib/format";
import { usePrefs } from "./prefs-provider";

type ReportShape = {
  protocol: string;
  interpretation: string;
  run: string;
  applied: number;
  changed: number;
  governedTokens: number;
  baselineTokens: number;
  memoryOn: { converted: number; n: number };
  memoryOff: { converted: number; n: number };
  holdout: { converted: number; n: number };
  segments: Record<string, number>;
};

export function EvidenceView({ report }: { report: ReportShape }) {
  const { prefs, pushToast } = usePrefs();
  const [mode, setMode] = useState<"chart" | "table">("chart");
  const [selectedSeg, setSelectedSeg] = useState<string>("");

  const armRows = [
    { arm: "Memory on (Cycle 2)", converted: report.memoryOn.converted, total: report.memoryOn.n, rate: ((100 * report.memoryOn.converted) / report.memoryOn.n).toFixed(2) + "%", def: "Approved lesson active during proposal run (simulated)" },
    { arm: "Memory off (Cycle 2)", converted: report.memoryOff.converted, total: report.memoryOff.n, rate: ((100 * report.memoryOff.converted) / report.memoryOff.n).toFixed(2) + "%", def: "Baseline without approved lessons (simulated)" },
    { arm: "Holdout (sealed)", converted: report.holdout.converted, total: report.holdout.n, rate: ((100 * report.holdout.converted) / report.holdout.n).toFixed(2) + "%", def: "Uncontacted reference group (simulated)" },
  ];

  const totalSeg = Object.values(report.segments).reduce((a, b) => a + b, 0);

  function downloadCsv() {
    exportRowsCsv(
      Object.entries(report.segments).map(([segment, count]) => ({ segment, count, share: `${((100 * count) / totalSeg).toFixed(1)}%` })),
      [{ key: "segment", label: "Segment" }, { key: "count", label: "Messages" }, { key: "share", label: "Share" }],
      "quiet-hours-seed-101-segments.csv"
    );
    pushToast({ title: "Downloaded CSV report", severity: "success" });
  }

  function downloadExcel() {
    exportRowsExcel(
      armRows.map((a) => ({ arm: a.arm, converted: a.converted, total: a.total, rate: a.rate })),
      [{ key: "arm", label: "Group" }, { key: "converted", label: "Converted" }, { key: "total", label: "Total accounts" }, { key: "rate", label: "Rate (simulated)" }],
      "quiet-hours-seed-101-results.xls",
      "Seed 101"
    );
    pushToast({ title: "Downloaded Excel report", severity: "success" });
  }

  return (
    <section className="wrap chapter product doc-fade-in">
      <nav aria-label="Breadcrumb" className="qh-breadcrumb">
        <Link href="/">Home</Link> / <b>Results (Simulated)</b>
      </nav>
      <div className="kicker">HISTORICAL RESULTS · SIMULATED · SEED 101</div>
      <h2>Campaign <em>evidence.</em></h2>
      <p>{report.protocol} {report.interpretation} Memory on produced one fewer conversion than memory off. The difference from holdout was −7.78 percentage points.</p>

      <div className="scores">
        {armRows.map((a) => (
          <div key={a.arm} title={a.def}>
            {a.arm}
            <strong>{a.rate}</strong>
            <small>{a.converted} of {a.total} converted · {a.def}</small>
          </div>
        ))}
      </div>

      <div className="chipRow" style={{ marginBottom: 16 }}>
        <button type="button" className={"chipBtn" + (mode === "chart" ? " selected" : "")} onClick={() => setMode("chart")}>
          <BarChart3 size={13} /> Chart view
        </button>
        <button type="button" className={"chipBtn" + (mode === "table" ? " selected" : "")} onClick={() => setMode("table")}>
          <Table2 size={13} /> Table view
        </button>
        <button type="button" className="chipBtn" onClick={downloadCsv}><Download size={13} /> Export CSV</button>
        <button type="button" className="chipBtn" onClick={downloadExcel}><Download size={13} /> Export Excel</button>
        <button type="button" className="chipBtn" onClick={() => window.print()}><Printer size={13} /> Print report</button>
        {selectedSeg && (
          <button type="button" className="chipBtn" onClick={() => setSelectedSeg("")}><RotateCcw size={13} /> Reset selection</button>
        )}
      </div>

      <div className="evidenceGrid">
        <article className="panel" style={{ margin: 0 }}>
          <h3>{formatNumber(totalSeg, prefs.numberLocale)} messages across {Object.keys(report.segments).length} segments</h3>
          <p className="qh-help">Simulated distribution · Click a segment to highlight it.</p>
          {mode === "chart" ? (
            <div className="qh-chart" role="img" aria-label="Message counts by customer segment">
              {Object.entries(report.segments).map(([k, v]) => {
                const pct = Math.round((v / totalSeg) * 100);
                return (
                  <button
                    type="button"
                    key={k}
                    className={"qh-bar-row qh-bar-btn" + (selectedSeg === k ? " selected" : "")}
                    onClick={() => setSelectedSeg(selectedSeg === k ? "" : k)}
                  >
                    <span className="qh-bar-label">{k.replaceAll("_", " ")}</span>
                    <div className="qh-bar-track">
                      <span className="qh-bar-fill good" style={{ width: `${Math.max(4, pct)}%` }} />
                    </div>
                    <b className="qh-num">{formatNumber(v, prefs.numberLocale)} ({pct}%)</b>
                  </button>
                );
              })}
              <small className="qh-axis-caption">Y-axis: Segment · X-axis: Share of {formatNumber(totalSeg, prefs.numberLocale)} simulated messages</small>
            </div>
          ) : (
            <div className="tableScroll">
              <table>
                <thead><tr><th>Segment</th><th className="qh-num">Messages</th><th className="qh-num">Share</th></tr></thead>
                <tbody>
                  {Object.entries(report.segments).map(([k, v]) => (
                    <tr key={k}><td>{k.replaceAll("_", " ")}</td><td className="qh-num">{formatNumber(v, prefs.numberLocale)}</td><td className="qh-num">{((100 * v) / totalSeg).toFixed(1)}%</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </article>

        <article className="panel" style={{ margin: 0 }}>
          <h3>What changed</h3>
          <p>The rule applied to <b>{formatNumber(report.applied, prefs.numberLocale)}</b> bids. <b>{formatNumber(report.changed, prefs.numberLocale)}</b> bids differed between independently generated arms. The revised comparison freezes proposals before applying the rule.</p>
          <p>The governed run used <b>{formatNumber(report.governedTokens, prefs.numberLocale)}</b> prompt tokens versus <b>{formatNumber(report.baselineTokens, prefs.numberLocale)}</b> for the baseline. This measures token use, not customer impact.</p>
          <div className="statusBanner" role="note" style={{ marginTop: 16 }}>
            <small><b>Honesty note:</b> All numbers on this page are <b>simulated</b> historical reference records from run <code>{report.run}</code> — not live customer revenue.</small>
          </div>
        </article>
      </div>

      <div className="inlineActions" style={{ marginTop: 24 }}>
        <Link href="/lab" className="pill">Inspect research lab <ArrowRight size={16} /></Link>
        <a href="/sample/report" download className="quietLink">Download raw JSON ↓</a>
      </div>
    </section>
  );
}
