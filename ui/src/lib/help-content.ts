export type HelpArticle = {
  id: string;
  category: string;
  title: string;
  summary: string;
  steps: string[];
  tip?: string;
};

export type GlossaryEntry = {
  term: string;
  plain: string;
  why: string;
};

export const HELP_ARTICLES: HelpArticle[] = [
  {
    id: "first-plan",
    category: "Getting started",
    title: "Create your first campaign plan in three steps",
    summary: "Set contact rules, import pseudonymous account IDs, and review one calm draft.",
    steps: [
      "Open Policy & imports and pick a contact limit (2 per week is recommended).",
      "Save an approved brand rule passage from your Meko knowledge base (or click Use sample passage).",
      "Upload your CSV file containing Account IDs only — never names, emails or ticket text.",
      "Open Campaigns and click Build campaign plan to review eligible accounts before approving.",
    ],
    tip: "Want to explore first without saving real data? Open Practice mode from the top navigation.",
  },
  {
    id: "csv-import",
    category: "Imports & exports",
    title: "Format your account spreadsheet cleanly",
    summary: "Prevent errors before uploading CSV or spreadsheet exports.",
    steps: [
      "Keep column headings on row 1: account, stage, preferred, contacts, consent, ticket, owner.",
      "Use pseudonymous Account IDs (for example AC101) — never real emails or phone numbers.",
      "Leading zeros (like 00104) are preserved automatically when exporting back out.",
      "Use Test run (Preview) inside the import wizard to inspect issues before saving.",
    ],
  },
  {
    id: "holds-vs-optouts",
    category: "Safety & privacy",
    title: "How support holds, protected accounts and opt-outs differ",
    summary: "Understand why an account is paused before contacting a customer.",
    steps: [
      "Support hold (P1 or P2 ticket): Temporary pause until Support resolves the issue.",
      "Protected / Partner account: Sales or a partner manages this relationship directly.",
      "Opted out: Customer declined marketing — cannot be overwritten by a fresh CSV import.",
      "Deleted: Removed permanently from Quiet Hours and blocked from reimport.",
    ],
  },
  {
    id: "team-invites",
    category: "Team & access",
    title: "Invite teammates optionally with role presets",
    summary: "Work solo as workspace owner or delegate specific views using one-time links.",
    steps: [
      "Open Team & invites in the workspace sidebar.",
      "Enter a teammate's email (typo warnings catch common mistakes like gmial.com).",
      "Pick a simple role preset (for example Support only or Campaigns only).",
      "Copy the one-time link (expires in 72 hours) and share it securely.",
    ],
  },
  {
    id: "troubleshoot-amp",
    category: "Troubleshooting",
    title: "Fix connection, timeout or stale revision notices",
    summary: "Common recovery steps when working across Meko Cloud and AMP.",
    steps: [
      "If the workspace reports an older revision (409), click Refresh to pull the latest state before saving.",
      "Long multi-agent plans run in the background (usually 1–3 minutes). Do not submit twice.",
      "Check the Service Status page to confirm backend and AMP reachability.",
      "Copy the error reference code (QH-XXXX) if you share an issue with your administrator.",
    ],
  },
];

export const GLOSSARY: GlossaryEntry[] = [
  { term: "Account ID", plain: "A pseudonymous code (like AC101) representing a customer without exposing their name or email.", why: "Protects customer privacy inside planning and AI prompts." },
  { term: "AMP", plain: "Quiet Hours' managed PostgreSQL database that stores policies, plans, invites and audit logs.", why: "Keeps every decision traceable and protected by role permissions." },
  { term: "Contact limit", plain: "The maximum number of promotional messages one account may receive in 7 days.", why: "Prevents inbox fatigue across separate teams." },
  { term: "Eligible", plain: "No open urgent ticket, opted in, direct ownership, and below the weekly contact limit.", why: "Only eligible accounts enter a campaign draft." },
  { term: "Holdout", plain: "A sealed group of accounts left uncontacted in research experiments.", why: "Provides a fair baseline when measuring simulated outcomes." },
  { term: "Lesson", plain: "An approved copy preference backed by enough observed results.", why: "Helps Cycle 2 reuse what worked after human review." },
  { term: "Meko Cloud", plain: "The shared memory, knowledge base and artifact store used by Quiet Hours agents.", why: "Lets specialist agents work from verified brand rules and approved lessons." },
  { term: "Opt-out", plain: "A customer preference declining marketing messages.", why: "Always respected, even across future CSV imports." },
  { term: "P1 / P2 ticket", plain: "An urgent or high-priority open customer support issue.", why: "Automatically pauses promotional outreach until Support resolves it." },
  { term: "Revision", plain: "A counter that goes up by 1 on every workspace save.", why: "Stops two people from accidentally overwriting each other's changes." },
  { term: "Simulated", plain: "Generated from a synthetic model, not real customer revenue.", why: "Keeps demo and lab metrics strictly honest." },
  { term: "Wilson interval", plain: "A conservative uncertainty range around a conversion rate.", why: "Prevents jumping to conclusions on small sample sizes." },
];

export const FAQS = [
  { q: "Does Quiet Hours actually email or message customers?", a: "No. Quiet Hours prepares, checks and exports a reviewed plan. You remain in control of delivery in your CRM." },
  { q: "Do I have to invite teammates?", a: "No. Inviting teammates is optional. The first signed-in user owns the workspace and already has all five tools." },
  { q: "Is Practice mode safe to experiment with?", a: "Yes. Practice mode runs strictly in your browser with sample data and saves nothing to your live AMP workspace." },
  { q: "What happens if my internet drops while editing a form?", a: "Your draft stays saved locally in your browser. Once reconnected, review and save it cleanly." },
  { q: "Why does the Field Guide mention Seed 101?", a: "Seed 101 is the honest historical simulated run preserved in Results (6.22% Memory ON vs 6.44% Memory OFF)." },
];

export const KEYBOARD_SHORTCUTS = [
  { keys: "Ctrl + K / ⌘ + K", action: "Open global search across pages, help and records" },
  { keys: "?", action: "Open contextual Help & Glossary drawer" },
  { keys: "Escape", action: "Close open dialog, side panel or menu" },
  { keys: "Ctrl + Enter", action: "Submit the active form" },
  { keys: "Ctrl + Z", action: "Undo the most recent reversible action (Practice / drafts)" },
  { keys: "Ctrl + Shift + Z", action: "Redo an undone action" },
  { keys: "Tab / Shift + Tab", action: "Move focus cleanly through controls in order" },
];

export const WHATS_NEW = [
  { date: "31 December 2026", title: "Full UX & accessibility redesign", desc: "Added Practice Mode, dark theme, text-size controls, language picker, global search, rich tables, export wizard (CSV/Excel/PDF), Status, Privacy and App Map pages." },
  { date: "31 December 2026", title: "Hosted Clerk & Render release", desc: "Verified direct Clerk workspace entry, scoped team invitations, async background jobs, and live AMP TLS connectivity." },
  { date: "30 December 2026", title: "Docs & onboarding refresh", desc: "Viewport-safe Field Guide, sample passage & CSV helpers, BOM/CRLF tolerant CSV parser and readiness banner." },
];

export const PAGE_HELP_MAP: Record<string, { title: string; body: string; articleId: string }> = {
  "/": { title: "Welcome to Quiet Hours", body: "Preview how Quiet Hours pauses outreach for holds and limits, try Practice Mode with no login, or open your live workspace.", articleId: "first-plan" },
  "/practice": { title: "Practice mode (sandbox)", body: "Explore every table, filter, bulk action, form, undo/redo, recycle bin and export safely. Nothing here writes to AMP or sends emails.", articleId: "first-plan" },
  "/tool": { title: "Your live workspace", body: "Manage contact policy, CSV imports, multi-agent campaign plans, holds, protection, consent and optional team invites.", articleId: "first-plan" },
  "/evidence": { title: "Historical results", body: "Inspect the preserved Seed 101 simulated report with labelled charts, table view, definitions and export options.", articleId: "holds-vs-optouts" },
  "/lab": { title: "Advanced research lab", body: "Separated technical console for Seed experiments, grounding checks and governance diagnostics.", articleId: "troubleshoot-amp" },
  "/docs": { title: "Field guide & glossary", body: "Read setup references, plain-language glossary terms, FAQs and printable quick-start steps.", articleId: "csv-import" },
  "/status": { title: "Service status", body: "Check live API, database, Meko specialist key and browser compatibility status.", articleId: "troubleshoot-amp" },
  "/privacy": { title: "Privacy & accessibility", body: "Plain explanation of what data Quiet Hours stores, how long it stays, how to export your preferences, and how to report issues.", articleId: "holds-vs-optouts" },
  "/map": { title: "Visual app map", body: "See every section of Quiet Hours in one place and jump directly to the task you need.", articleId: "first-plan" },
};

export const APP_MAP_SECTIONS = [
  { group: "Start & explore", items: [
    { name: "Home", href: "/", role: "Everyone", desc: "Overview, live example preview and quick launch." },
    { name: "Practice mode", href: "/practice", role: "Everyone (no login)", desc: "Interactive sandbox with sample data, undo/redo, charts and exports." },
    { name: "Visual app map", href: "/map", role: "Everyone", desc: "One-glance directory of all pages and workspace areas." },
  ]},
  { group: "Live workspace (sign-in required)", items: [
    { name: "Campaigns", href: "/tool?role=lifecycle", role: "Lifecycle / Owner", desc: "Build, review, approve and export plans; inspect lessons & decision trail." },
    { name: "Policy & imports", href: "/tool?role=operations", role: "Operations / Owner", desc: "Set weekly contact caps, channels, brand rules and upload CRM CSVs." },
    { name: "Support holds", href: "/tool?role=support", role: "Support / Owner", desc: "Place or resolve P1/P2 holds to pause promotional outreach." },
    { name: "Account protection", href: "/tool?role=sales", role: "Sales / Owner", desc: "Protect strategic or partner-managed accounts." },
    { name: "Privacy & consent", href: "/tool?role=privacy", role: "Privacy / Owner", desc: "Record opt-outs, remove accounts permanently and view access logs." },
  ]},
  { group: "Reports, docs & trust", items: [
    { name: "Results (Simulated)", href: "/evidence", role: "Everyone", desc: "Seed 101 historical findings with chart/table toggle and downloads." },
    { name: "Field guide & glossary", href: "/docs", role: "Everyone", desc: "Setup instructions, technical specs, plain glossary and FAQs." },
    { name: "Service status", href: "/status", role: "Everyone", desc: "Live backend health, AMP status and browser checks." },
    { name: "Privacy & accessibility", href: "/privacy", role: "Everyone", desc: "Data notice, retention rules, local backup download and closure steps." },
    { name: "Advanced research lab", href: "/lab", role: "Advanced / Operator", desc: "Experiment lab separated from everyday planning." },
  ]},
];
