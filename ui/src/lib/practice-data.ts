export type PracticeAccount = {
  account: string;
  stage: "activation" | "reengagement" | "post_resolution";
  preferred: "email" | "in_app_badge" | "sms_push";
  contacts: number;
  consent: "yes" | "no";
  ticket: "none" | "P1" | "P2" | "resolved";
  owner: "direct" | "sales" | "partner";
  notes?: string;
  targetDate?: string;
  estimatedValue?: number;
  locked?: boolean;
  archived?: boolean;
  updatedAt: string;
  updatedBy: string;
  versions: { at: string; by: string; snapshot: Record<string, unknown>; note: string }[];
};

export type PracticePolicy = {
  cap: number;
  channels: ("email" | "in_app_badge" | "sms_push")[];
  passage: string;
  blocked: string[];
};

export const POLICY_TEMPLATES: { id: string; name: string; badge: string; desc: string; policy: PracticePolicy }[] = [
  {
    id: "support-first",
    name: "Support-first (Recommended)",
    badge: "Recommended",
    desc: "Quiet weekly cap of 2 messages, pauses sales and promos whenever a high-priority ticket is open.",
    policy: {
      cap: 2,
      channels: ["email", "in_app_badge"],
      passage: "Never invent discounts or SLA numbers.",
      blocked: ["Last chance", "hurry", "guaranteed"],
    },
  },
  {
    id: "onboarding",
    name: "Calm onboarding",
    badge: "Activation",
    desc: "Gentle welcome tips over email and in-app badges with up to 3 messages a week.",
    policy: {
      cap: 3,
      channels: ["email", "in_app_badge"],
      passage: "Share clear next steps based only on published setup guides.",
      blocked: ["limited time", "act now"],
    },
  },
  {
    id: "strict",
    name: "Strict enterprise",
    badge: "Conservative",
    desc: "Single email per week, zero SMS/push, and tight promotional phrase blocking.",
    policy: {
      cap: 1,
      channels: ["email"],
      passage: "Do not promise unapproved pricing, custom terms or uptime targets.",
      blocked: ["discount", "free trial", "urgent", "exclusive"],
    },
  },
];

export const SAMPLE_PRACTICE_ACCOUNTS: PracticeAccount[] = [
  {
    account: "AC-00101",
    stage: "activation",
    preferred: "email",
    contacts: 0,
    consent: "yes",
    ticket: "none",
    owner: "direct",
    notes: "Sample onboarding account — ready for a welcome message.",
    targetDate: "2027-01-05",
    estimatedValue: 18000,
    updatedAt: "2026-12-30T10:15:00Z",
    updatedBy: "Sample loader",
    versions: [],
  },
  {
    account: "AC-00102",
    stage: "activation",
    preferred: "in_app_badge",
    contacts: 1,
    consent: "yes",
    ticket: "none",
    owner: "direct",
    notes: "Sample user who prefers quiet in-app tips.",
    targetDate: "2027-01-06",
    estimatedValue: 12500,
    updatedAt: "2026-12-30T11:20:00Z",
    updatedBy: "Sample loader",
    versions: [],
  },
  {
    account: "AC-00103",
    stage: "reengagement",
    preferred: "email",
    contacts: 0,
    consent: "yes",
    ticket: "P1",
    owner: "direct",
    notes: "Paused automatically because a P1 support ticket is open.",
    targetDate: "2027-01-07",
    estimatedValue: 45000,
    locked: true,
    updatedAt: "2026-12-31T06:00:00Z",
    updatedBy: "Support desk (sample)",
    versions: [],
  },
  {
    account: "AC-00104",
    stage: "post_resolution",
    preferred: "email",
    contacts: 1,
    consent: "yes",
    ticket: "resolved",
    owner: "direct",
    notes: "Ticket resolved yesterday — suitable for a gentle check-in.",
    targetDate: "2027-01-03",
    estimatedValue: 22000,
    updatedAt: "2026-12-29T16:40:00Z",
    updatedBy: "Sample loader",
    versions: [],
  },
  {
    account: "AC-00105",
    stage: "reengagement",
    preferred: "sms_push",
    contacts: 2,
    consent: "yes",
    ticket: "none",
    owner: "direct",
    notes: "Already reached the 2-contact weekly limit.",
    targetDate: "2027-01-12",
    estimatedValue: 9000,
    updatedAt: "2026-12-31T04:10:00Z",
    updatedBy: "Sample loader",
    versions: [],
  },
  {
    account: "AC-00106",
    stage: "activation",
    preferred: "email",
    contacts: 0,
    consent: "yes",
    ticket: "none",
    owner: "sales",
    notes: "Protected by Sales — kept out of automated campaigns.",
    targetDate: "2027-01-08",
    estimatedValue: 75000,
    updatedAt: "2026-12-28T09:05:00Z",
    updatedBy: "Sales team (sample)",
    versions: [],
  },
  {
    account: "AC-00107",
    stage: "post_resolution",
    preferred: "email",
    contacts: 0,
    consent: "no",
    ticket: "resolved",
    owner: "direct",
    notes: "Opted out of marketing messages.",
    targetDate: "2027-01-15",
    estimatedValue: 15000,
    updatedAt: "2026-12-27T14:55:00Z",
    updatedBy: "Privacy desk (sample)",
    versions: [],
  },
  {
    account: "AC-00108",
    stage: "reengagement",
    preferred: "email",
    contacts: 0,
    consent: "yes",
    ticket: "none",
    owner: "partner",
    notes: "Managed by a partner account team.",
    targetDate: "2027-01-09",
    estimatedValue: 31000,
    updatedAt: "2026-12-26T12:00:00Z",
    updatedBy: "Sample loader",
    versions: [],
  },
];

export const SAMPLE_MESSAGE_TEMPLATES: Record<PracticeAccount["stage"], string> = {
  activation: "Here is a quick two-step guide to finish your setup whenever you have a spare moment.",
  reengagement: "Would a brief summary of what changed since your last visit be useful this week?",
  post_resolution: "Thanks for working with support. Reply anytime if the fix still needs attention.",
};

export function practiceEligibility(a: PracticeAccount, p: PracticePolicy): string {
  if (a.archived) return "Archived";
  if (a.consent === "no") return "Opted out";
  if (a.ticket === "P1" || a.ticket === "P2") return "Support hold";
  if (a.owner !== "direct") return a.owner === "sales" ? "Protected (Sales)" : "Partner managed";
  if (a.contacts >= p.cap) return "At weekly limit";
  if (!p.channels.includes(a.preferred)) return "Channel paused";
  return "Eligible";
}
