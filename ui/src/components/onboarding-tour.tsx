"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, ArrowRight, CheckCircle2, Pause, Play, Sparkles, X } from "lucide-react";
import { usePrefs } from "./prefs-provider";
import { LANG_LABELS } from "@/lib/i18n";
import type { CurrencyCode, DateFmt, Lang } from "@/lib/prefs";

const STEPS = [
  {
    id: "welcome",
    kicker: "STEP 1 OF 4 · WELCOME",
    title: "Plan calm, respectful customer outreach",
    body: "Quiet Hours brings marketing, sales and support into one shared workspace. Every message checks weekly limits, open urgent tickets and opt-outs before approval.",
    caption: "Tip: Nothing is sent to real customers from Quiet Hours. You review and export the plan.",
  },
  {
    id: "formats",
    kicker: "STEP 2 OF 4 · YOUR FORMATS",
    title: "Pick your language & display formats",
    body: "Choose how dates, numbers and labels appear across your screens. You can change these anytime in Settings.",
    caption: "Full month names prevent day/month confusion across teams.",
  },
  {
    id: "practice",
    kicker: "STEP 3 OF 4 · TRY SAFELY",
    title: "Explore with sample data or start blank",
    body: "Use Practice mode to test adding records, filtering, bulk edits, undo/redo and exports without touching real AMP records — or jump straight into your workspace.",
    caption: "Practice mode saves only inside your browser and has a one-click reset.",
  },
  {
    id: "done",
    kicker: "STEP 4 OF 4 · READY",
    title: "You’re ready to begin",
    body: "Replay this walkthrough anytime from the Help menu (`?` key). Need assistance during setup? Open Help → Support & feedback.",
    caption: "Clear next step: open Practice mode or sign in to your live workspace.",
  },
];

export function OnboardingTour() {
  const { tourOpen, setTourOpen, prefs, updatePrefs, openHelp, pushToast } = usePrefs();
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    if (!tourOpen || !playing) return;
    if (step >= STEPS.length - 1) {
      setPlaying(false);
      return;
    }
    const timer = setTimeout(() => setStep((s) => Math.min(STEPS.length - 1, s + 1)), 4500);
    return () => clearTimeout(timer);
  }, [tourOpen, playing, step]);

  if (!tourOpen) return null;

  const current = STEPS[step];
  const pct = Math.round(((step + 1) / STEPS.length) * 100);

  function finish() {
    updatePrefs({ setupDismissed: true, setupSteps: { ...prefs.setupSteps, tour: true } });
    setTourOpen(false);
    setPlaying(false);
    pushToast({ title: "Walkthrough complete", body: "You can replay it anytime from Help.", severity: "success" });
  }

  return (
    <div
      className="qh-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Guided welcome walkthrough"
      onClick={(e) => { if (e.target === e.currentTarget) setTourOpen(false); }}
    >
      <div className="qh-tour doc-fade-in">
        <header className="sectionTitle">
          <span className="kicker"><Sparkles size={14} /> {current.kicker}</span>
          <div className="chipRow">
            <button type="button" className="chipBtn" onClick={() => setPlaying((p) => !p)} aria-pressed={playing}>
              {playing ? <><Pause size={12} /> Pause captions</> : <><Play size={12} /> Auto-play</>}
            </button>
            <button type="button" className="chipBtn" onClick={() => { updatePrefs({ setupDismissed: true }); setTourOpen(false); setPlaying(false); }}>
              Skip
            </button>
            <button type="button" className="iconBtn" aria-label="Close walkthrough" onClick={() => setTourOpen(false)}>
              <X size={16} />
            </button>
          </div>
        </header>

        <div className="qh-progress-track" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Setup progress">
          <span style={{ width: pct + "%" }} />
        </div>

        <h2>{current.title}</h2>
        <p>{current.body}</p>

        {current.id === "formats" && (
          <div className="qh-two-col" style={{ marginBlock: 16 }}>
            <label>Language
              <select value={prefs.lang} onChange={(e) => updatePrefs({ lang: e.target.value as Lang })}>
                {(Object.keys(LANG_LABELS) as Lang[]).map((l) => <option key={l} value={l}>{LANG_LABELS[l]}</option>)}
              </select>
            </label>
            <label>Date format
              <select value={prefs.dateFormat} onChange={(e) => updatePrefs({ dateFormat: e.target.value as DateFmt })}>
                <option value="dmy-long">31 December 2026</option>
                <option value="mdy-long">December 31, 2026</option>
                <option value="iso">2026-12-31</option>
              </select>
            </label>
            <label>Currency example
              <select value={prefs.currency} onChange={(e) => updatePrefs({ currency: e.target.value as CurrencyCode })}>
                <option value="INR">INR (₹)</option>
                <option value="USD">USD ($)</option>
                <option value="GBP">GBP (£)</option>
              </select>
            </label>
          </div>
        )}

        {current.id === "practice" && (
          <div className="chipRow" style={{ marginBlock: 14 }}>
            <Link href="/practice" className="pill" onClick={finish}>Open Practice mode <ArrowRight size={15} /></Link>
            <Link href="/practice?mode=blank" className="secondary" onClick={finish}>Start blank</Link>
            <Link href="/tool" className="secondary" onClick={finish}>Go to live workspace</Link>
          </div>
        )}

        {current.id === "done" && (
          <div className="statusBanner ok" role="status">
            <div className="statusHead"><CheckCircle2 size={16} /><b>Next step ready</b></div>
            <small>Try creating your first record in Practice mode, or open Help for setup support.</small>
          </div>
        )}

        <div className="qh-caption" aria-live="polite">
          Caption: {current.caption}
        </div>

        <footer className="qh-tour-foot">
          <div className="chipRow">
            <button type="button" className="chipBtn" onClick={() => { setTourOpen(false); openHelp("support"); }}>
              Need help?
            </button>
            <button type="button" className="chipBtn" onClick={() => { setTourOpen(false); setPlaying(false); }}>
              Resume later
            </button>
          </div>
          <div className="chipRow">
            <button type="button" className="secondary" disabled={step === 0} onClick={() => setStep((s) => s - 1)}>
              <ArrowLeft size={14} /> Back
            </button>
            {step < STEPS.length - 1 ? (
              <button type="button" className="pill" onClick={() => setStep((s) => s + 1)}>
                Next <ArrowRight size={14} />
              </button>
            ) : (
              <button type="button" className="pill" onClick={finish}>
                Finish walkthrough <CheckCircle2 size={14} />
              </button>
            )}
          </div>
        </footer>
      </div>
    </div>
  );
}
