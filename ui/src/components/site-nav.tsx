"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  ArrowUpRight,
  BarChart3,
  Bell,
  BookOpen,
  Compass,
  HelpCircle,
  Menu,
  Moon,
  Search,
  Sliders,
  Sparkles,
  Sun,
  X,
} from "lucide-react";
import { useState } from "react";
import { Show, SignInButton, SignUpButton, UserButton } from "@clerk/nextjs";
import { usePrefs } from "./prefs-provider";
import { useDict } from "@/lib/i18n";

export function Wordmark() {
  return (
    <Link href="/" className="wordmark" aria-label="Quiet Hours home">
      <svg viewBox="0 0 40 40" width="34" height="34" aria-hidden="true">
        <circle cx="20" cy="20" r="19" fill="currentColor" />
        <path fill="#faf8ef" d="M24 6a14 14 0 1 0 10 18A14 14 0 0 1 24 6" />
        <path fill="#ffcc82" d="M29 7q0 6 6 6-6 0-6 6 0-6-6-6 6 0 6-6" />
      </svg>
      <span>Quiet Hours</span>
    </Link>
  );
}

const clerkEnabled = Boolean(process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY);

export function SiteNav() {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const { prefs, updatePrefs, unreadCount, setSearchOpen, openHelp, setSettingsOpen, setNotifsOpen } = usePrefs();
  const dict = useDict(prefs.lang);

  if (path === "/tool") return null;

  const navItems = [
    { href: "/practice", label: dict.practice, icon: Sparkles },
    { href: "/evidence", label: dict.results, icon: BarChart3 },
    { href: "/docs", label: dict.fieldGuide, icon: BookOpen },
    { href: "/status", label: dict.status, icon: Activity },
    { href: "/map", label: dict.appMap, icon: Compass },
  ];

  const isDark = prefs.theme === "dark";

  return (
    <header className="mast">
      <div className="wrap">
        <Wordmark />

        <nav className={open ? "shown" : ""} aria-label="Main navigation" onClick={() => setOpen(false)}>
          {navItems.map(({ href, label, icon: Icon }) => (
            <Link key={href} href={href} aria-current={path === href ? "page" : undefined}>
              <Icon size={15} aria-hidden="true" />
              <span>{label}</span>
            </Link>
          ))}
          <div className="mobileNavExtras">
            <button type="button" className="chipBtn" onClick={() => setNotifsOpen(true)}><Bell size={14} /> {dict.notifications}{unreadCount > 0 ? ` (${unreadCount})` : ""}</button>
            <button type="button" className="chipBtn" onClick={() => openHelp("page")}><HelpCircle size={14} /> {dict.help}</button>
            <button type="button" className="chipBtn" onClick={() => setSettingsOpen(true)}><Sliders size={14} /> {dict.settings}</button>
            <button type="button" className="chipBtn" onClick={() => updatePrefs({ theme: isDark ? "light" : "dark" })}>{isDark ? <Sun size={14} /> : <Moon size={14} />} {isDark ? "Light" : "Dark"}</button>
            {clerkEnabled ? (
              <>
                <Show when="signed-out">
                  <Link className="chipBtn" href="/sign-in">{dict.signIn}</Link>
                  <Link className="pill" href="/sign-up">{dict.getStarted}</Link>
                </Show>
                <Show when="signed-in">
                  <Link className="pill" href="/tool">{dict.openWorkspace}</Link>
                </Show>
              </>
            ) : (
              <Link className="pill" href="/tool">{dict.openWorkspace}</Link>
            )}
          </div>
        </nav>

        <div className="navActions">
          <button
            type="button"
            className="navToolBtn"
            aria-label="Global search (Ctrl+K)"
            title="Search (Ctrl+K)"
            onClick={() => setSearchOpen(true)}
          >
            <Search size={16} aria-hidden="true" />
            <span className="navToolLabel">{dict.search}</span>
          </button>

          <button
            type="button"
            className="iconBtn navDesktopOnly"
            aria-label={unreadCount > 0 ? `Notifications (${unreadCount} unread)` : "Notifications"}
            title="Notifications"
            onClick={() => setNotifsOpen(true)}
            style={{ position: "relative" }}
          >
            <Bell size={15} aria-hidden="true" />
            {unreadCount > 0 && <span className="qh-badge-dot" aria-hidden="true">{unreadCount}</span>}
          </button>

          <button
            type="button"
            className="iconBtn navDesktopOnly"
            aria-label="Open help and glossary"
            title="Help (?)"
            onClick={() => openHelp("page")}
          >
            <HelpCircle size={15} aria-hidden="true" />
          </button>

          <button
            type="button"
            className="iconBtn navDesktopOnly"
            aria-label="Open settings"
            title="Settings"
            onClick={() => setSettingsOpen(true)}
          >
            <Sliders size={15} aria-hidden="true" />
          </button>

          <button
            type="button"
            className="iconBtn navDesktopOnly"
            aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
            title={isDark ? "Light theme" : "Dark theme"}
            onClick={() => updatePrefs({ theme: isDark ? "light" : "dark" })}
          >
            {isDark ? <Sun size={15} aria-hidden="true" /> : <Moon size={15} aria-hidden="true" />}
          </button>

          <div className="navDesktopOnly navAuthGroup">
            {clerkEnabled ? (
              <>
                <Show when="signed-out">
                  <SignInButton mode="redirect">
                    <button type="button" className="quietLink navAuthBtn">{dict.signIn}</button>
                  </SignInButton>
                  <SignUpButton mode="redirect">
                    <button type="button" className="pill">{dict.getStarted} <ArrowUpRight size={15} aria-hidden="true" /></button>
                  </SignUpButton>
                </Show>
                <Show when="signed-in">
                  <Link className="pill" href="/tool">{dict.openWorkspace} <ArrowUpRight size={15} aria-hidden="true" /></Link>
                  <UserButton />
                </Show>
              </>
            ) : (
              <Link className="pill" href="/tool">{dict.openWorkspace} <ArrowUpRight size={15} aria-hidden="true" /></Link>
            )}
          </div>
        </div>

        <button
          type="button"
          className="toggle iconBtn"
          aria-label="Toggle navigation menu"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          {open ? <X size={18} /> : <Menu size={18} />}
        </button>
      </div>
    </header>
  );
}
