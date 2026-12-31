export type Lang = "en" | "hi" | "es";
export type ThemeMode = "light" | "dark" | "system";
export type TextSize = "normal" | "large" | "xlarge";
export type Density = "comfortable" | "compact";
export type DateFmt = "dmy-long" | "mdy-long" | "iso";
export type NumberLocale = "en-IN" | "en-US" | "en-GB";
export type CurrencyCode = "INR" | "USD" | "GBP";
export type Complexity = "basic" | "advanced";

export type OrgTerms = {
  account: string;
  campaign: string;
  hold: string;
  lesson: string;
};

export type NotificationPrefs = {
  importantOnly: boolean;
  emailDigest: "off" | "daily" | "weekly";
  channels: { inApp: boolean; browser: boolean };
  types: { jobs: boolean; invites: boolean; reminders: boolean; maintenance: boolean };
  quietStart: string;
  quietEnd: string;
};

export type NotificationItem = {
  id: string;
  title: string;
  body: string;
  severity: "info" | "success" | "warning" | "critical";
  kind: "jobs" | "invites" | "reminders" | "maintenance" | "system";
  createdAt: string;
  read: boolean;
  href?: string;
  snoozedUntil?: string | null;
  groupKey?: string;
};

export type SupportTicket = {
  ref: string;
  kind: "support" | "feedback" | "accessibility" | "slowness" | "error";
  subject: string;
  message: string;
  page: string;
  attachmentName?: string;
  createdAt: string;
  status: "Saved locally (ready to copy or email)";
};

export type SavedSearch = {
  id: string;
  name: string;
  scope: string;
  query: string;
  filter: string;
  createdAt: string;
};

export type Prefs = {
  lang: Lang;
  theme: ThemeMode;
  textSize: TextSize;
  density: Density;
  dateFormat: DateFmt;
  numberLocale: NumberLocale;
  currency: CurrencyCode;
  timeZone: string;
  complexity: Complexity;
  showTips: boolean;
  lowData: boolean;
  reducedMotion: boolean;
  sidebarCollapsed: boolean;
  readOnly: boolean;
  rememberFilters: boolean;
  autoBackup: boolean;
  dismissedAnnouncements: string[];
  pinned: { label: string; href: string }[];
  recent: { label: string; href: string; at: string }[];
  savedSearches: SavedSearch[];
  recentSearches: string[];
  terms: OrgTerms;
  notifPrefs: NotificationPrefs;
  setupDismissed: boolean;
  setupSteps: Record<string, boolean>;
  guidedDone: Record<string, boolean>;
  articleRatings: Record<string, "yes" | "no">;
  lastBackupAt: string | null;
  lastErrorRef: string | null;
};

export const DEFAULT_TERMS: OrgTerms = {
  account: "Account",
  campaign: "Campaign plan",
  hold: "Pause",
  lesson: "Lesson",
};

export const DEFAULT_PREFS: Prefs = {
  lang: "en",
  theme: "light",
  textSize: "normal",
  density: "comfortable",
  dateFormat: "dmy-long",
  numberLocale: "en-IN",
  currency: "INR",
  timeZone: "Asia/Kolkata",
  complexity: "basic",
  showTips: true,
  lowData: false,
  reducedMotion: false,
  sidebarCollapsed: false,
  readOnly: false,
  rememberFilters: true,
  autoBackup: true,
  dismissedAnnouncements: [],
  pinned: [
    { label: "Workspace", href: "/tool" },
    { label: "Practice mode", href: "/practice" },
  ],
  recent: [],
  savedSearches: [],
  recentSearches: [],
  terms: { ...DEFAULT_TERMS },
  notifPrefs: {
    importantOnly: true,
    emailDigest: "off",
    channels: { inApp: true, browser: false },
    types: { jobs: true, invites: true, reminders: true, maintenance: true },
    quietStart: "21:00",
    quietEnd: "08:00",
  },
  setupDismissed: false,
  setupSteps: {},
  guidedDone: {},
  articleRatings: {},
  lastBackupAt: null,
  lastErrorRef: null,
};

export const PREF_PRESETS: Record<string, { label: string; description: string; patch: Partial<Prefs> }> = {
  balanced: {
    label: "Recommended (Default)",
    description: "Warm light theme, standard text size, basic controls and quiet notifications.",
    patch: {
      theme: "light",
      textSize: "normal",
      density: "comfortable",
      complexity: "basic",
      showTips: true,
      lowData: false,
      reducedMotion: false,
    },
  },
  readable: {
    label: "Easy reading",
    description: "Larger text, extra spacing, reduced motion and helpful tips turned on.",
    patch: {
      theme: "light",
      textSize: "large",
      density: "comfortable",
      complexity: "basic",
      showTips: true,
      reducedMotion: true,
    },
  },
  night: {
    label: "Dark & focused",
    description: "High-contrast dark theme with compact spacing and reduced motion.",
    patch: {
      theme: "dark",
      textSize: "normal",
      density: "compact",
      reducedMotion: true,
    },
  },
  power: {
    label: "Experienced team",
    description: "Compact tables, advanced filters, bulk actions and tips switched off.",
    patch: {
      complexity: "advanced",
      density: "compact",
      showTips: false,
    },
  },
};

export const PREFS_STORAGE_KEY = "qh-ui-prefs-v2";
export const NOTIFS_STORAGE_KEY = "qh-ui-notifs-v2";
export const SUPPORT_STORAGE_KEY = "qh-ui-support-v2";

export function loadJson<T>(key: string, fallback: T): T {
  if (typeof window === "undefined") return fallback;
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return fallback;
    const parsed = JSON.parse(raw);
    if (typeof fallback === "object" && fallback !== null && !Array.isArray(fallback)) {
      return { ...fallback, ...parsed };
    }
    return parsed as T;
  } catch {
    return fallback;
  }
}

export function saveJson<T>(key: string, value: T): boolean {
  if (typeof window === "undefined") return false;
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
    return true;
  } catch {
    return false;
  }
}
