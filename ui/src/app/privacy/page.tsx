"use client";

import Link from "next/link";
import { Download, ShieldCheck } from "lucide-react";
import { usePrefs } from "@/components/prefs-provider";
import { exportJsonBackup } from "@/lib/format";

export default function PrivacyPage() {
  const { prefs, notifications, supportTickets, openHelp, pushToast } = usePrefs();

  function exportPersonal() {
    exportJsonBackup(
      { exportedAt: new Date().toISOString(), preferences: prefs, notifications, supportRequests: supportTickets },
      `quiet-hours-personal-data-${new Date().toISOString().slice(0, 10)}.json`
    );
    pushToast({ title: "Downloaded personal browser data", severity: "success" });
  }

  return (
    <section className="wrap chapter product doc-fade-in">
      <nav aria-label="Breadcrumb" className="qh-breadcrumb">
        <Link href="/">Home</Link> / <b>Privacy &amp; accessibility</b>
      </nav>
      <div className="kicker"><ShieldCheck size={13} /> PLAIN-LANGUAGE NOTICE</div>
      <h2>Privacy &amp; <em>accessibility.</em></h2>
      <p>Quiet Hours is designed to coordinate customer outreach while collecting as little personal information as possible.</p>

      <div className="evidenceGrid" style={{ marginTop: 20 }}>
        <article className="panel" style={{ margin: 0 }}>
          <h3>Why we collect each item</h3>
          <ul className="qh-list">
            <li><b>Your sign-in email (Clerk):</b> Identifies your workspace and checks team invitation emails.</li>
            <li><b>Account IDs (CRM imports):</b> Pseudonymous codes only (like AC101). Do not upload names, emails, phones or raw ticket text.</li>
            <li><b>Consent &amp; support flags:</b> Used to pause outreach automatically during opt-outs or urgent tickets.</li>
            <li><b>Display preferences:</b> Theme, language, date format and tips stay only in your browser.</li>
          </ul>
        </article>

        <article className="panel" style={{ margin: 0 }}>
          <h3>Retention, exports &amp; account closure</h3>
          <ul className="qh-list">
            <li>Deleting a CRM record removes the profile, history and linked chat turns in this workspace. It blocks reimport and invalidates active lessons. Previously exported files, de-identified artifacts and provider backups are separate.</li>
            <li>Quiet AI keeps up to 40 turns per person, role and workspace for up to 30 days. The service clears expired responses on startup and hourly while awake.</li>
            <li>The privacy view shows the latest 100 audit events. Older audit records and deletion markers remain for accountability.</li>
            <li><b>Practice mode:</b> Stored strictly in your browser; clear anytime with “Remove sample data”.</li>
            <li><b>Closing your account:</b> Export any needed data first, remove invited teammates in Team &amp; invites, then manage your account through the profile menu (Clerk).</li>
          </ul>
          <div className="chipRow" style={{ marginTop: 12 }}>
            <button type="button" className="pill" onClick={exportPersonal}><Download size={14} /> Download my browser data</button>
          </div>
        </article>
      </div>

      <article className="panel" style={{ marginTop: 20 }}>
        <h3>Accessibility commitment</h3>
        <p>Quiet Hours supports full keyboard navigation, visible focus outlines, screen-reader labels, adjustable text sizes, light and dark high-contrast themes, reduced motion, non-colour status labels, pinch-to-zoom, and accessible dialogs with Escape dismissal.</p>
        <div className="chipRow">
          <button type="button" className="chipBtn" onClick={() => openHelp("support")}>Report an accessibility problem</button>
          <button type="button" className="chipBtn" onClick={() => openHelp("shortcuts")}>View keyboard shortcuts</button>
        </div>
      </article>
    </section>
  );
}
