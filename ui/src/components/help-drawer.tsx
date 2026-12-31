"use client";

import { useMemo, useState } from "react";
import { usePathname } from "next/navigation";
import Link from "next/link";
import {
  BookOpen,
  Check,
  Copy,
  HelpCircle,
  Keyboard,
  LifeBuoy,
  Printer,
  Search,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  Wrench,
  X,
} from "lucide-react";
import { usePrefs } from "./prefs-provider";
import {
  FAQS,
  GLOSSARY,
  HELP_ARTICLES,
  KEYBOARD_SHORTCUTS,
  PAGE_HELP_MAP,
  WHATS_NEW,
} from "@/lib/help-content";
import { fuzzyMatch, formatDate } from "@/lib/format";

const TABS = [
  { id: "page", label: "This page", icon: HelpCircle },
  { id: "articles", label: "Articles", icon: BookOpen },
  { id: "glossary", label: "Glossary", icon: Search },
  { id: "shortcuts", label: "Shortcuts", icon: Keyboard },
  { id: "support", label: "Support & feedback", icon: LifeBuoy },
];

export function HelpDrawer() {
  const path = usePathname();
  const {
    helpOpen,
    setHelpOpen,
    helpTab,
    openHelp,
    prefs,
    updatePrefs,
    setTourOpen,
    supportTickets,
    addSupportTicket,
    pushToast,
  } = usePrefs();
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState<"support" | "feedback" | "accessibility" | "slowness" | "error">("support");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [attachment, setAttachment] = useState<string>("");
  const [copiedRef, setCopiedRef] = useState("");

  const pageHelp = PAGE_HELP_MAP[path] || PAGE_HELP_MAP["/"];

  const filteredArticles = useMemo(
    () => HELP_ARTICLES.filter((a) => fuzzyMatch(`${a.title} ${a.summary} ${a.category} ${a.steps.join(" ")}`, query)),
    [query]
  );

  const filteredGlossary = useMemo(
    () => GLOSSARY.filter((g) => fuzzyMatch(`${g.term} ${g.plain} ${g.why}`, query)),
    [query]
  );

  if (!helpOpen) return null;

  function rateArticle(id: string, vote: "yes" | "no") {
    updatePrefs({ articleRatings: { ...prefs.articleRatings, [id]: vote } });
    pushToast({ title: "Thanks for the feedback", body: "Your rating is saved in your browser preferences.", severity: "success" });
  }

  function submitSupport(e: React.FormEvent) {
    e.preventDefault();
    if (!subject.trim() || !message.trim()) return;
    const ticket = addSupportTicket({
      kind,
      subject: subject.trim(),
      message: message.trim(),
      page: path,
      attachmentName: attachment || undefined,
    });
    setSubject("");
    setMessage("");
    setAttachment("");
    pushToast({
      title: `Request saved (${ticket.ref})`,
      body: "Copy the summary to share with your workspace owner or support email.",
      severity: "success",
    });
  }

  async function copyTicket(t: { ref: string; kind: string; subject: string; message: string; page: string }) {
    const text = `Reference: ${t.ref}\nType: ${t.kind}\nPage: ${t.page}\nSubject: ${t.subject}\n\n${t.message}`;
    await navigator.clipboard.writeText(text).catch(() => {});
    setCopiedRef(t.ref);
    setTimeout(() => setCopiedRef(""), 1800);
  }

  return (
    <div
      className="qh-drawer-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Help and learning centre"
      onClick={(e) => { if (e.target === e.currentTarget) setHelpOpen(false); }}
    >
      <aside className="qh-drawer doc-fade-in">
        <header className="qh-drawer-head">
          <div>
            <span className="kicker">HELP &amp; LEARNING</span>
            <h2>How can we help?</h2>
          </div>
          <button type="button" className="iconBtn" aria-label="Close help" onClick={() => setHelpOpen(false)}>
            <X size={16} />
          </button>
        </header>

        <div className="qh-drawer-tabs" role="tablist" aria-label="Help sections">
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={helpTab === t.id}
              className={"chipBtn" + (helpTab === t.id ? " selected" : "")}
              onClick={() => openHelp(t.id)}
            >
              <t.icon size={13} /> {t.label}
            </button>
          ))}
        </div>

        <div className="qh-drawer-body">
          {helpTab === "page" && (
            <div className="qh-stack">
              <div className="qh-info-card">
                <h3>{pageHelp.title}</h3>
                <p>{pageHelp.body}</p>
                <div className="chipRow">
                  <button type="button" className="pill" onClick={() => { setHelpOpen(false); setTourOpen(true); }}>
                    <Sparkles size={15} /> Replay guided tour
                  </button>
                  <button type="button" className="chipBtn" onClick={() => window.print()}>
                    <Printer size={14} /> Print quick-start
                  </button>
                </div>
              </div>

              <div className="qh-info-card">
                <h3>Practice exercises</h3>
                <ul className="qh-list">
                  <li><Link href="/practice" onClick={() => setHelpOpen(false)}>1. Add a sample account and see eligibility change live</Link></li>
                  <li><Link href="/practice?tab=search" onClick={() => setHelpOpen(false)}>2. Filter by P1 ticket holds and save the search</Link></li>
                  <li><Link href="/practice?tab=import" onClick={() => setHelpOpen(false)}>3. Preview a CSV import without saving anything real</Link></li>
                </ul>
              </div>

              <div className="qh-info-card">
                <h3>What’s new</h3>
                {WHATS_NEW.map((w) => (
                  <div key={w.title} className="qh-mini-item">
                    <small>{w.date}</small>
                    <b>{w.title}</b>
                    <p>{w.desc}</p>
                  </div>
                ))}
              </div>

              <label className="qh-toggle-row">
                <input
                  type="checkbox"
                  checked={prefs.showTips}
                  onChange={(e) => updatePrefs({ showTips: e.target.checked })}
                />
                <span>Show one helpful tip at a time while working</span>
              </label>
            </div>
          )}

          {helpTab === "articles" && (
            <div className="qh-stack">
              <div className="search">
                <Search size={16} />
                <input
                  type="search"
                  placeholder="Search help articles & FAQs…"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  aria-label="Search help articles"
                />
              </div>
              {filteredArticles.map((a) => (
                <article key={a.id} className="qh-info-card">
                  <span className="tag good">{a.category}</span>
                  <h3>{a.title}</h3>
                  <p>{a.summary}</p>
                  <ol className="qh-ol">
                    {a.steps.map((s) => <li key={s}>{s}</li>)}
                  </ol>
                  {a.tip && <small className="qh-tip">Tip: {a.tip}</small>}
                  <div className="qh-rate-row">
                    <small>Did this help?</small>
                    <button
                      type="button"
                      className={"chipBtn" + (prefs.articleRatings[a.id] === "yes" ? " selected" : "")}
                      onClick={() => rateArticle(a.id, "yes")}
                    >
                      <ThumbsUp size={12} /> Yes
                    </button>
                    <button
                      type="button"
                      className={"chipBtn" + (prefs.articleRatings[a.id] === "no" ? " selected" : "")}
                      onClick={() => rateArticle(a.id, "no")}
                    >
                      <ThumbsDown size={12} /> No
                    </button>
                  </div>
                </article>
              ))}
              <div className="qh-info-card">
                <h3><Wrench size={15} /> Frequently asked questions</h3>
                {FAQS.map((f) => (
                  <details key={f.q} className="qh-faq">
                    <summary>{f.q}</summary>
                    <p>{f.a}</p>
                  </details>
                ))}
              </div>
            </div>
          )}

          {helpTab === "glossary" && (
            <div className="qh-stack">
              <div className="search">
                <Search size={16} />
                <input
                  type="search"
                  placeholder="Look up a word or abbreviation…"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  aria-label="Search glossary"
                />
              </div>
              {filteredGlossary.map((g) => (
                <div key={g.term} className="qh-info-card">
                  <h3>{g.term}</h3>
                  <p>{g.plain}</p>
                  <small>Why it matters: {g.why}</small>
                </div>
              ))}
            </div>
          )}

          {helpTab === "shortcuts" && (
            <div className="qh-stack">
              <div className="qh-info-card">
                <h3>Keyboard shortcuts</h3>
                <div className="qh-shortcut-list">
                  {KEYBOARD_SHORTCUTS.map((s) => (
                    <div key={s.keys} className="qh-shortcut-row">
                      <kbd>{s.keys}</kbd>
                      <span>{s.action}</span>
                    </div>
                  ))}
                </div>
              </div>
              <div className="qh-info-card">
                <h3>Need a printable reference?</h3>
                <p>Use Print quick-start to keep this guide beside your desk or save it as PDF.</p>
                <button type="button" className="chipBtn" onClick={() => window.print()}>
                  <Printer size={14} /> Print quick-start sheet
                </button>
              </div>
            </div>
          )}

          {helpTab === "support" && (
            <div className="qh-stack">
              <div className="qh-info-card">
                <h3>Contact &amp; support hours</h3>
                <p>
                  This workspace is self-hosted by your team. Live chat and phone lines are not operated by Quiet Hours.
                  Typical team review window: Monday–Friday, 9:00 AM–6:00 PM ({prefs.timeZone}).
                </p>
                {prefs.lastErrorRef && (
                  <small>Latest error reference: <code>{prefs.lastErrorRef}</code></small>
                )}
              </div>

              <form className="qh-info-card qh-form" onSubmit={submitSupport}>
                <h3>Send feedback or report a problem</h3>
                <label htmlFor="sup-kind">Topic *
                  <select id="sup-kind" value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
                    <option value="support">Need help using a feature</option>
                    <option value="feedback">Suggest an improvement</option>
                    <option value="accessibility">Report an accessibility issue</option>
                    <option value="slowness">Report slow loading</option>
                    <option value="error">Report an error</option>
                  </select>
                </label>
                <label htmlFor="sup-subject">Short summary *
                  <input id="sup-subject" required maxLength={100} value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="For example: CSV import skipped row 4" />
                </label>
                <label htmlFor="sup-msg">What happened? *
                  <textarea id="sup-msg" required maxLength={800} value={message} onChange={(e) => setMessage(e.target.value)} placeholder="Describe what you expected and what you saw." />
                </label>
                <label htmlFor="sup-file">Attach screenshot (optional, saved by filename only)
                  <input id="sup-file" type="file" accept="image/*" onChange={(e) => setAttachment(e.target.files?.[0]?.name || "")} />
                </label>
                <button type="submit" className="pill">Save request &amp; create reference</button>
              </form>

              {supportTickets.length > 0 && (
                <div className="qh-info-card">
                  <h3>Your saved requests ({supportTickets.length})</h3>
                  {supportTickets.map((t) => (
                    <div key={t.ref} className="qh-mini-item">
                      <div className="sectionTitle">
                        <code>{t.ref}</code>
                        <button type="button" className="chipBtn" onClick={() => void copyTicket(t)}>
                          {copiedRef === t.ref ? <Check size={12} /> : <Copy size={12} />}
                          {copiedRef === t.ref ? "Copied" : "Copy report"}
                        </button>
                      </div>
                      <b>{t.subject}</b>
                      <small>{t.kind} · {formatDate(t.createdAt, prefs.dateFormat, prefs.timeZone, true)}</small>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </aside>
    </div>
  );
}
