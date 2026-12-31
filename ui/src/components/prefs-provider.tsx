"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  DEFAULT_PREFS,
  NOTIFS_STORAGE_KEY,
  PREFS_STORAGE_KEY,
  SUPPORT_STORAGE_KEY,
  loadJson,
  saveJson,
  type NotificationItem,
  type Prefs,
  type SupportTicket,
} from "@/lib/prefs";
import { makeErrorRef } from "@/lib/format";

export type ToastItem = {
  id: string;
  title: string;
  body?: string;
  severity: "info" | "success" | "warning" | "error";
  errorRef?: string;
  undoLabel?: string;
  onUndo?: () => void;
  onRetry?: () => void;
  sticky?: boolean;
};

export type SearchRecord = {
  id: string;
  label: string;
  detail: string;
  href?: string;
  onSelect?: () => void;
};

type PrefsContextValue = {
  prefs: Prefs;
  updatePrefs: (patch: Partial<Prefs>) => void;
  resetPrefs: () => void;
  notifications: NotificationItem[];
  unreadCount: number;
  addNotification: (n: Omit<NotificationItem, "id" | "createdAt" | "read">) => void;
  markAllRead: () => void;
  markRead: (id: string) => void;
  snoozeNotification: (id: string, minutes?: number) => void;
  clearNotifications: () => void;
  toasts: ToastItem[];
  pushToast: (t: Omit<ToastItem, "id">) => string;
  dismissToast: (id: string) => void;
  supportTickets: SupportTicket[];
  addSupportTicket: (t: Omit<SupportTicket, "ref" | "createdAt" | "status">) => SupportTicket;
  online: boolean;
  searchOpen: boolean;
  setSearchOpen: (v: boolean) => void;
  helpOpen: boolean;
  setHelpOpen: (v: boolean) => void;
  helpTab: string;
  openHelp: (tab?: string) => void;
  settingsOpen: boolean;
  setSettingsOpen: (v: boolean) => void;
  tourOpen: boolean;
  setTourOpen: (v: boolean) => void;
  notifsOpen: boolean;
  setNotifsOpen: (v: boolean) => void;
  extraRecords: SearchRecord[];
  setExtraRecords: (recs: SearchRecord[]) => void;
  recordRecent: (label: string, href: string) => void;
  togglePin: (label: string, href: string) => void;
  addRecentSearch: (q: string) => void;
};

const PrefsContext = createContext<PrefsContextValue | null>(null);

const INITIAL_NOTIFS: NotificationItem[] = [
  {
    id: "welcome-note",
    title: "Welcome to Quiet Hours",
    body: "You can explore every table and workflow safely in Practice mode before signing in.",
    severity: "info",
    kind: "system",
    createdAt: "2026-12-31T08:00:00Z",
    read: true,
    href: "/practice",
  },
];

export function PrefsProvider({ children }: { children: React.ReactNode }) {
  const [prefs, setPrefs] = useState<Prefs>(DEFAULT_PREFS);
  const [hydrated, setHydrated] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>(INITIAL_NOTIFS);
  const [supportTickets, setSupportTickets] = useState<SupportTicket[]>([]);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [online, setOnline] = useState(true);
  const [searchOpen, setSearchOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [helpTab, setHelpTab] = useState("page");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [tourOpen, setTourOpen] = useState(false);
  const [notifsOpen, setNotifsOpen] = useState(false);
  const [extraRecords, setExtraRecords] = useState<SearchRecord[]>([]);

  useEffect(() => {
    const loaded = loadJson<Prefs>(PREFS_STORAGE_KEY, DEFAULT_PREFS);
    setPrefs({
      ...DEFAULT_PREFS,
      ...loaded,
      terms: { ...DEFAULT_PREFS.terms, ...(loaded.terms || {}) },
      notifPrefs: {
        ...DEFAULT_PREFS.notifPrefs,
        ...(loaded.notifPrefs || {}),
        channels: { ...DEFAULT_PREFS.notifPrefs.channels, ...(loaded.notifPrefs?.channels || {}) },
        types: { ...DEFAULT_PREFS.notifPrefs.types, ...(loaded.notifPrefs?.types || {}) },
      },
    });
    setNotifications(loadJson<NotificationItem[]>(NOTIFS_STORAGE_KEY, INITIAL_NOTIFS));
    setSupportTickets(loadJson<SupportTicket[]>(SUPPORT_STORAGE_KEY, []));
    setOnline(typeof navigator !== "undefined" ? navigator.onLine : true);
    setHydrated(true);
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    saveJson(PREFS_STORAGE_KEY, prefs);
    const root = document.documentElement;
    const resolvedTheme =
      prefs.theme === "system"
        ? window.matchMedia("(prefers-color-scheme: dark)").matches
          ? "dark"
          : "light"
        : prefs.theme;
    root.dataset.theme = resolvedTheme;
    root.dataset.textSize = prefs.textSize;
    root.dataset.density = prefs.density;
    root.dataset.motion = prefs.reducedMotion ? "reduced" : "normal";
    root.dataset.lowData = prefs.lowData ? "true" : "false";
    root.lang = prefs.lang;
  }, [prefs, hydrated]);

  useEffect(() => {
    if (!hydrated) return;
    saveJson(NOTIFS_STORAGE_KEY, notifications);
  }, [notifications, hydrated]);

  useEffect(() => {
    if (!hydrated) return;
    saveJson(SUPPORT_STORAGE_KEY, supportTickets);
  }, [supportTickets, hydrated]);

  useEffect(() => {
    const onOnline = () => {
      setOnline(true);
      setToasts((prev) => [
        ...prev,
        { id: crypto.randomUUID(), title: "Connection restored", body: "You are back online. You can save queued drafts now.", severity: "success" },
      ]);
    };
    const onOffline = () => setOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const target = e.target as HTMLElement | null;
      const typing = target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.tagName === "SELECT" || target.isContentEditable);
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((v) => !v);
      } else if (e.key === "?" && !typing) {
        e.preventDefault();
        setHelpTab("page");
        setHelpOpen(true);
      } else if (e.key === "Escape") {
        setSearchOpen(false);
        setHelpOpen(false);
        setSettingsOpen(false);
        setNotifsOpen(false);
        setTourOpen(false);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const updatePrefs = useCallback((patch: Partial<Prefs>) => {
    setPrefs((prev) => ({ ...prev, ...patch }));
  }, []);

  const resetPrefs = useCallback(() => {
    setPrefs({ ...DEFAULT_PREFS });
  }, []);

  const isInQuietHours = useCallback((p: Prefs) => {
    const now = new Date();
    const cur = now.getHours() * 60 + now.getMinutes();
    const [sh, sm] = (p.notifPrefs.quietStart || "21:00").split(":").map(Number);
    const [eh, em] = (p.notifPrefs.quietEnd || "08:00").split(":").map(Number);
    const start = sh * 60 + sm;
    const end = eh * 60 + em;
    if (start === end) return false;
    return start < end ? cur >= start && cur < end : cur >= start || cur < end;
  }, []);

  const addNotification = useCallback(
    (n: Omit<NotificationItem, "id" | "createdAt" | "read">) => {
      setNotifications((prev) => {
        if (n.groupKey && prev.some((x) => !x.read && x.groupKey === n.groupKey)) {
          return prev;
        }
        const entry: NotificationItem = {
          ...n,
          id: crypto.randomUUID(),
          createdAt: new Date().toISOString(),
          read: n.severity !== "critical" && isInQuietHours(prefs) && prefs.notifPrefs.importantOnly,
        };
        return [entry, ...prev].slice(0, 60);
      });
    },
    [isInQuietHours, prefs]
  );

  const markAllRead = useCallback(() => {
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
  }, []);

  const markRead = useCallback((id: string) => {
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, read: true } : n)));
  }, []);

  const snoozeNotification = useCallback((id: string, minutes = 60) => {
    const until = new Date(Date.now() + minutes * 60_000).toISOString();
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, snoozedUntil: until, read: true } : n)));
  }, []);

  const clearNotifications = useCallback(() => {
    setNotifications([]);
  }, []);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const pushToast = useCallback((t: Omit<ToastItem, "id">) => {
    const id = crypto.randomUUID();
    const errorRef = t.severity === "error" ? t.errorRef || makeErrorRef() : t.errorRef;
    const item: ToastItem = { ...t, id, errorRef };
    if (errorRef) {
      setPrefs((prev) => ({ ...prev, lastErrorRef: errorRef }));
    }
    setToasts((prev) => [...prev.slice(-3), item]);
    if (!t.sticky && t.severity !== "error") {
      // Long enough to read comfortably (7 seconds).
      setTimeout(() => {
        setToasts((prev) => prev.filter((x) => x.id !== id));
      }, 7000);
    }
    return id;
  }, []);

  const addSupportTicket = useCallback((t: Omit<SupportTicket, "ref" | "createdAt" | "status">) => {
    const ticket: SupportTicket = {
      ...t,
      ref: makeErrorRef(),
      createdAt: new Date().toISOString(),
      status: "Saved locally (ready to copy or email)",
    };
    setSupportTickets((prev) => [ticket, ...prev].slice(0, 30));
    return ticket;
  }, []);

  const openHelp = useCallback((tab = "page") => {
    setHelpTab(tab);
    setHelpOpen(true);
  }, []);

  const recordRecent = useCallback((label: string, href: string) => {
    setPrefs((prev) => {
      const next = [{ label, href, at: new Date().toISOString() }, ...prev.recent.filter((x) => x.href !== href)].slice(0, 8);
      return { ...prev, recent: next };
    });
  }, []);

  const togglePin = useCallback((label: string, href: string) => {
    setPrefs((prev) => {
      const exists = prev.pinned.some((p) => p.href === href);
      return {
        ...prev,
        pinned: exists ? prev.pinned.filter((p) => p.href !== href) : [...prev.pinned, { label, href }].slice(0, 8),
      };
    });
  }, []);

  const addRecentSearch = useCallback((q: string) => {
    const trimmed = q.trim();
    if (!trimmed) return;
    setPrefs((prev) => ({
      ...prev,
      recentSearches: [trimmed, ...prev.recentSearches.filter((x) => x !== trimmed)].slice(0, 6),
    }));
  }, []);

  const unreadCount = notifications.filter(
    (n) => !n.read && (!n.snoozedUntil || Date.parse(n.snoozedUntil) <= Date.now())
  ).length;

  return (
    <PrefsContext.Provider
      value={{
        prefs,
        updatePrefs,
        resetPrefs,
        notifications,
        unreadCount,
        addNotification,
        markAllRead,
        markRead,
        snoozeNotification,
        clearNotifications,
        toasts,
        pushToast,
        dismissToast,
        supportTickets,
        addSupportTicket,
        online,
        searchOpen,
        setSearchOpen,
        helpOpen,
        setHelpOpen,
        helpTab,
        openHelp,
        settingsOpen,
        setSettingsOpen,
        tourOpen,
        setTourOpen,
        notifsOpen,
        setNotifsOpen,
        extraRecords,
        setExtraRecords,
        recordRecent,
        togglePin,
        addRecentSearch,
      }}
    >
      {children}
    </PrefsContext.Provider>
  );
}

export function usePrefs(): PrefsContextValue {
  const ctx = useContext(PrefsContext);
  if (!ctx) throw new Error("usePrefs must be used inside PrefsProvider");
  return ctx;
}
