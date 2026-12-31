"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Check,
  Clock3,
  Compass,
  Headphones,
  Layers3,
  Pause,
  Play,
  ShieldCheck,
  Sparkles,
  Users,
} from "lucide-react";

import { Wordmark } from "@/components/site-nav";
import { usePrefs } from "@/components/prefs-provider";
import { useDict } from "@/lib/i18n";
import { roles } from "@/lib/roles";

const examples = [
  { name: "Maya Chen", initials: "MC", intent: "Win-back email", state: "On hold", reason: "High-priority ticket open", note: "Resume after support resolves the issue.", icon: Headphones },
  { name: "Arjun Rao", initials: "AR", intent: "Product promotion", state: "At limit", reason: "Two contacts in the past week", note: "Wait until a contact leaves the weekly window.", icon: Clock3 },
  { name: "Sara Silva", initials: "SS", intent: "Welcome message", state: "Eligible", reason: "Email preferred · No active holds", note: "Ready for a lifecycle manager to review.", icon: Check },
];

export default function Home() {
  const [i, set] = useState(0);
  const [autoPlay, setAutoPlay] = useState(false);
  const { prefs, setTourOpen } = usePrefs();
  const dict = useDict(prefs.lang);
  const item = examples[i];

  useEffect(() => {
    if (!autoPlay || prefs.reducedMotion) return;
    const t = setInterval(() => set((n) => (n + 1) % examples.length), 4500);
    return () => clearInterval(t);
  }, [autoPlay, prefs.reducedMotion]);

  return (
    <div className="product">
      <section className="hero">

        <div className="wash" />
        <div className="wrap heroInner">
          <div className="pitch">
            <span className="kicker">
              <span className="line" /> CUSTOMER CONTACT PLANNING
            </span>
            <h1>
              {dict.heroTitleA}
              <br />
              {dict.heroTitleB}
              <br />
              <em>{dict.heroTitleEm}</em>
            </h1>
            <p>{dict.heroBody}</p>
            <div className="inlineActions">
              <Link className="pill big" href="/tool">
                {dict.getStarted} <ArrowRight size={18} />
              </Link>
              <Link className="secondary" href="/practice">
                <Sparkles size={15} style={{ display: "inline", marginRight: 6 }} />
                {dict.tryPractice}
              </Link>
              <button type="button" className="quietLink" onClick={() => setTourOpen(true)}>
                {dict.watchWalkthrough} <ArrowUpRight size={15} />
              </button>
            </div>
          </div>

          <div className="exampleStage">
            {!prefs.lowData && <button data-example={i} className="postmaster" aria-label="Show another contact decision" onClick={() => set((i+1)%3)} />}
          <div className="preview">
            <div className="person">
              <div className="avatar" aria-hidden="true">{item.initials}</div>
              <div>
                <strong>{item.name}</strong>
                <small>{item.intent}</small>
              </div>
              <span className={"tag " + (i === 2 ? "good" : "")}>
                {i === 2 ? <Check /> : <Pause />}
                {item.state}
              </span>
            </div>
            <div className="why" aria-live="polite">
              <item.icon size={19} aria-hidden="true" />
              <div>
                <b>{item.reason}</b>
                <small>{item.note}</small>
              </div>
            </div>
            <div className="controls">
              <span>Example {i + 1} of 3</span>
              <div>
                <button
                  type="button"
                  aria-label={autoPlay ? "Pause example rotation" : "Auto-rotate examples"}
                  title={autoPlay ? "Pause" : "Auto-rotate"}
                  onClick={() => setAutoPlay((p) => !p)}
                >
                  {autoPlay ? <Pause size={14} /> : <Play size={14} />}
                </button>
                <button type="button" aria-label="Previous example" onClick={() => set((i + 2) % 3)}>
                  <ArrowLeft />
                </button>
                <button type="button" aria-label="Next example" onClick={() => set((i + 1) % 3)}>
                  <ArrowRight />
                </button>
              </div>
            </div>
          </div>
        </div>
        </div>
      </section>

      <div className="band">
        <div className="wrap">
          {[
            [Users, "Shared customer history"],
            [Clock3, "Contact limits"],
            [ShieldCheck, "Consent checks"],
            [BookOpen, "Campaign learnings"],
          ].map(([Icon, label]) => (
            <div key={String(label)}>
              <Icon size={21} aria-hidden="true" />
              {String(label)}
            </div>
          ))}
        </div>
      </div>

      <section className="wrap chapter" id="flow">
        <div className="kicker">{dict.howItWorks.toUpperCase()}</div>
        <h2>One plan across <em>every team.</em></h2>
        <div className="steps">
          {[
            [Users, "Bring context together", "Import pseudonymous account IDs, preferences, contact counts and open issues from your CRM."],
            [Layers3, "Review one recommendation", "Research, audience, copy and channel agents prepare a single calm draft. Holds and opt-outs take priority."],
            [BookOpen, "Learn from outcomes", "Bring observed results back from your CRM. Review the evidence before a lesson shapes the next plan."],
          ].map(([Icon, title, desc], j) => (
            <article key={j}>
              <div><Icon aria-hidden="true" />0{j + 1}</div>
              <h3>{String(title)}</h3>
              <p>{String(desc)}</p>
            </article>
          ))}
        </div>
      </section>

      <section id="teams">
        <div className="wrap teamGrid">
          <div>
            <div className="kicker">ONE WORKSPACE</div>
            <h2>Work solo or <br /><em>with your team.</em></h2>
            <p>Manage campaigns, contact rules and customer requests in one place. Invite teammates optionally and choose which tools they can use.</p>
            <div className="chipRow" style={{ marginTop: 18 }}>
              <Link href="/map" className="quietLink"><Compass size={15} /> View visual app map</Link>
            </div>
          </div>
          <div>
            {roles.map((r) => (
              <Link key={r.id} href={"/tool?role=" + r.id}>
                <r.icon aria-hidden="true" />
                <div>
                  <b>{r.tool}</b>
                  <small>{r.summary}</small>
                </div>
                <ArrowUpRight aria-hidden="true" />
              </Link>
            ))}
          </div>
        </div>
      </section>

      <section className="wrap chapter" id="results">
        <div className="kicker">INTEGRATION REPORT · SEED 101 · SIMULATED</div>
        <h2>What the first run <em>showed.</em></h2>
        <p>Conversion was lower with memory enabled. The original run generated different proposals in each arm, so this difference cannot be attributed to memory alone.</p>
        <div className="scores">
          {[
            ["Memory on", "6.22%", "28 of 450"],
            ["Memory off", "6.44%", "29 of 450"],
            ["Holdout", "14.00%", "7 of 50"],
          ].map((v) => (
            <div key={v[0]}>
              {v[0]}
              <strong>{v[1]}</strong>
              <small>{v[2]} converted (simulated)</small>
            </div>
          ))}
        </div>
        <div className="inlineActions">
          <Link href="/evidence" className="pill">Explore the results <ArrowRight size={16} /></Link>
          <Link className="quietLink" href="/lab">Advanced research lab <ArrowUpRight size={15} /></Link>
        </div>
      </section>

      <footer>
        <div className="wrap">
          <Wordmark />
          <span>Customer context powered by Meko Cloud · Planning only, no real emails sent</span>
          <div className="chipRow" style={{ margin: 0 }}>
            <Link href="/docs">Field guide</Link>
            <Link href="/status">Status</Link>
            <Link href="/privacy">Privacy</Link>
            <Link href="/map">App map</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
