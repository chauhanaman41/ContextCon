"use client";

import { useState } from "react";
import { Download, RotateCcw, Search, Sliders, X } from "lucide-react";
import { usePrefs } from "./prefs-provider";
import { DEFAULT_TERMS, PREF_PRESETS, type CurrencyCode, type DateFmt, type Lang, type NumberLocale, type ThemeMode, type TextSize } from "@/lib/prefs";
import { LANG_LABELS } from "@/lib/i18n";
import { exportJsonBackup, formatCurrency, formatDate, formatNumber } from "@/lib/format";

export function SettingsDrawer() {
  const { settingsOpen, setSettingsOpen, prefs, updatePrefs, resetPrefs, pushToast, supportTickets, notifications } = usePrefs();
  const [query, setQuery] = useState("");

  if (!settingsOpen) return null;

  const q = query.trim().toLowerCase();
  const show = (keywords: string) => !q || keywords.toLowerCase().includes(q);

  function downloadMyPrefs() {
    const at = new Date().toISOString();
    exportJsonBackup(
      { exportedAt: at, preferences: prefs, notifications, supportRequests: supportTickets },
      `quiet-hours-preferences-${at.slice(0, 10)}.json`
    );
    updatePrefs({ lastBackupAt: at });
    pushToast({ title: "Personal settings backup downloaded", severity: "success" });
  }

  return (
    <div
      className="qh-drawer-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Workspace settings and preferences"
      onClick={(e) => { if (e.target === e.currentTarget) setSettingsOpen(false); }}
    >
      <aside className="qh-drawer doc-fade-in">
        <header className="qh-drawer-head">
          <div>
            <span className="kicker">PREFERENCES</span>
            <h2><Sliders size={20} style={{ display: "inline", marginRight: 6 }} /> Settings</h2>
          </div>
          <button type="button" className="iconBtn" aria-label="Close settings" onClick={() => setSettingsOpen(false)}>
            <X size={16} />
          </button>
        </header>

        <div className="qh-drawer-body qh-stack">
          <div className="search">
            <Search size={16} />
            <input
              type="search"
              placeholder="Search settings (theme, language, dates, alerts…)"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              aria-label="Search within settings"
            />
          </div>

          {show("preset recommended readable dark power") && (
            <section className="qh-info-card">
              <h3>Quick presets</h3>
              <p>Choose a starting setup and adjust any setting below. Changes preview instantly.</p>
              <div className="qh-stack-sm">
                {Object.entries(PREF_PRESETS).map(([id, preset]) => (
                  <button
                    key={id}
                    type="button"
                    className="qh-preset-btn"
                    onClick={() => {
                      updatePrefs(preset.patch);
                      pushToast({ title: `Applied "${preset.label}" preset`, severity: "success" });
                    }}
                  >
                    <b>{preset.label}</b>
                    <small>{preset.description}</small>
                  </button>
                ))}
              </div>
            </section>
          )}

          {show("theme dark light text size spacing density motion low data read only") && (
            <section className="qh-info-card qh-form">
              <h3>Display &amp; accessibility</h3>
              <label>Colour theme
                <select value={prefs.theme} onChange={(e) => updatePrefs({ theme: e.target.value as ThemeMode })}>
                  <option value="light">Light (warm paper)</option>
                  <option value="dark">Dark (high contrast)</option>
                  <option value="system">Match device setting</option>
                </select>
                <small className="qh-help">Adjusts background and ink contrast across every page.</small>
              </label>

              <label>Text size
                <select value={prefs.textSize} onChange={(e) => updatePrefs({ textSize: e.target.value as TextSize })}>
                  <option value="normal">Standard (default)</option>
                  <option value="large">Large (+12%)</option>
                  <option value="xlarge">Extra large (+24%)</option>
                </select>
              </label>

              <label>Table spacing
                <select value={prefs.density} onChange={(e) => updatePrefs({ density: e.target.value as "comfortable" | "compact" })}>
                  <option value="comfortable">Comfortable (easier to scan)</option>
                  <option value="compact">Compact (more rows on screen)</option>
                </select>
              </label>

              <label className="qh-toggle-row">
                <input type="checkbox" checked={prefs.reducedMotion} onChange={(e) => updatePrefs({ reducedMotion: e.target.checked })} />
                <span>Reduce screen animations</span>
              </label>
              <label className="qh-toggle-row">
                <input type="checkbox" checked={prefs.lowData} onChange={(e) => updatePrefs({ lowData: e.target.checked })} />
                <span>Low data mode (hides decorative illustrations)</span>
              </label>
              <label className="qh-toggle-row">
                <input type="checkbox" checked={prefs.readOnly} onChange={(e) => updatePrefs({ readOnly: e.target.checked })} />
                <span>Read-only viewing mode (prevents accidental edits)</span>
              </label>
            </section>
          )}

          {show("language date format currency number time zone locale") && (
            <section className="qh-info-card qh-form">
              <h3>Language &amp; formats</h3>
              <label>Interface language
                <select value={prefs.lang} onChange={(e) => updatePrefs({ lang: e.target.value as Lang })}>
                  {(Object.keys(LANG_LABELS) as Lang[]).map((l) => (
                    <option key={l} value={l}>{LANG_LABELS[l]}</option>
                  ))}
                </select>
              </label>
              <label>Date format
                <select value={prefs.dateFormat} onChange={(e) => updatePrefs({ dateFormat: e.target.value as DateFmt })}>
                  <option value="dmy-long">31 December 2026 (recommended)</option>
                  <option value="mdy-long">December 31, 2026</option>
                  <option value="iso">2026-12-31 (ISO)</option>
                </select>
                <small className="qh-help">Preview: {formatDate("2026-12-31T10:30:00Z", prefs.dateFormat, prefs.timeZone)}</small>
              </label>
              <label>Number format
                <select value={prefs.numberLocale} onChange={(e) => updatePrefs({ numberLocale: e.target.value as NumberLocale })}>
                  <option value="en-IN">India (1,25,000)</option>
                  <option value="en-US">United States (125,000)</option>
                  <option value="en-GB">United Kingdom (125,000)</option>
                </select>
              </label>
              <label>Currency display example
                <select value={prefs.currency} onChange={(e) => updatePrefs({ currency: e.target.value as CurrencyCode })}>
                  <option value="INR">INR (₹)</option>
                  <option value="USD">USD ($)</option>
                  <option value="GBP">GBP (£)</option>
                </select>
                <small className="qh-help">Preview: {formatNumber(125000, prefs.numberLocale)} · {formatCurrency(125000, prefs.currency, prefs.numberLocale)}</small>
              </label>
              <label>Time zone
                <select value={prefs.timeZone} onChange={(e) => updatePrefs({ timeZone: e.target.value })}>
                  <option value="Asia/Kolkata">India Standard Time (Asia/Kolkata)</option>
                  <option value="UTC">UTC</option>
                  <option value="Europe/London">London (Europe/London)</option>
                  <option value="America/New_York">New York (America/New_York)</option>
                  <option value="America/Los_Angeles">Pacific (America/Los_Angeles)</option>
                </select>
              </label>
            </section>
          )}

          {show("basic advanced complexity tips filters remember") && (
            <section className="qh-info-card qh-form">
              <h3>Complexity &amp; tips</h3>
              <label>Workspace view mode
                <select value={prefs.complexity} onChange={(e) => updatePrefs({ complexity: e.target.value as "basic" | "advanced" })}>
                  <option value="basic">Basic (recommended — fewer controls)</option>
                  <option value="advanced">Advanced (shows bulk actions, columns &amp; lab links)</option>
                </select>
              </label>
              <label className="qh-toggle-row">
                <input type="checkbox" checked={prefs.showTips} onChange={(e) => updatePrefs({ showTips: e.target.checked })} />
                <span>Show contextual tips</span>
              </label>
              <label className="qh-toggle-row">
                <input type="checkbox" checked={prefs.rememberFilters} onChange={(e) => updatePrefs({ rememberFilters: e.target.checked })} />
                <span>Remember my last table filters</span>
              </label>
              <label className="qh-toggle-row">
                <input type="checkbox" checked={prefs.autoBackup} onChange={(e) => updatePrefs({ autoBackup: e.target.checked })} />
                <span>Autosave local drafts while editing</span>
              </label>
            </section>
          )}

          {show("notification quiet hours digest alerts") && (
            <section className="qh-info-card qh-form">
              <h3>Notifications &amp; quiet hours</h3>
              <label className="qh-toggle-row">
                <input
                  type="checkbox"
                  checked={prefs.notifPrefs.importantOnly}
                  onChange={(e) => updatePrefs({ notifPrefs: { ...prefs.notifPrefs, importantOnly: e.target.checked } })}
                />
                <span>Notify only about what matters (quiet default)</span>
              </label>
              <div className="qh-two-col">
                <label>Quiet hours start
                  <input
                    type="time"
                    value={prefs.notifPrefs.quietStart}
                    onChange={(e) => updatePrefs({ notifPrefs: { ...prefs.notifPrefs, quietStart: e.target.value } })}
                  />
                </label>
                <label>Quiet hours end
                  <input
                    type="time"
                    value={prefs.notifPrefs.quietEnd}
                    onChange={(e) => updatePrefs({ notifPrefs: { ...prefs.notifPrefs, quietEnd: e.target.value } })}
                  />
                </label>
              </div>
              <label>Summary digest preference
                <select
                  value={prefs.notifPrefs.emailDigest}
                  onChange={(e) => updatePrefs({ notifPrefs: { ...prefs.notifPrefs, emailDigest: e.target.value as "off" | "daily" | "weekly" } })}
                >
                  <option value="off">Off (in-app only)</option>
                  <option value="daily">Daily summary note (planned)</option>
                  <option value="weekly">Weekly summary note (planned)</option>
                </select>
                <small className="qh-help">Email delivery is not enabled in this build; this saves your preference locally.</small>
              </label>
            </section>
          )}

          {show("organisation terms custom rename labels") && (
            <section className="qh-info-card qh-form">
              <h3>Your organisation’s words</h3>
              <p>Rename everyday terms to match how your team talks.</p>
              <div className="qh-two-col">
                <label>Word for “Account”
                  <input maxLength={24} value={prefs.terms.account} onChange={(e) => updatePrefs({ terms: { ...prefs.terms, account: e.target.value || DEFAULT_TERMS.account } })} />
                </label>
                <label>Word for “Campaign plan”
                  <input maxLength={24} value={prefs.terms.campaign} onChange={(e) => updatePrefs({ terms: { ...prefs.terms, campaign: e.target.value || DEFAULT_TERMS.campaign } })} />
                </label>
              </div>
            </section>
          )}

          {show("backup download reset personal data privacy") && (
            <section className="qh-info-card">
              <h3>Data &amp; layout reset</h3>
              <small>Last backup: {prefs.lastBackupAt ? formatDate(prefs.lastBackupAt, prefs.dateFormat, prefs.timeZone, true) : "Not created yet"}</small>
              <div className="chipRow">
                <button type="button" className="chipBtn" onClick={downloadMyPrefs}>
                  <Download size={14} /> Download my settings
                </button>
                <button
                  type="button"
                  className="chipBtn"
                  onClick={() => {
                    resetPrefs();
                    pushToast({ title: "Layout & preferences reset to default", severity: "info" });
                  }}
                >
                  <RotateCcw size={14} /> Reset to default layout
                </button>
              </div>
            </section>
          )}
        </div>
      </aside>
    </div>
  );
}
