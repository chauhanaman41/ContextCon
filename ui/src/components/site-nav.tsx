"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowUpRight, Menu, X } from "lucide-react";
import { useState } from "react";
import { Show, SignInButton, SignUpButton, UserButton } from "@clerk/nextjs";

export function Wordmark() {
  return (
    <Link href="/" className="wordmark">
      <svg viewBox="0 0 40 40" width="36" height="36" aria-hidden>
        <circle cx="20" cy="20" r="19" fill="currentColor" />
        <path fill="#faf8ef" d="M24 6a14 14 0 1 0 10 18A14 14 0 0 1 24 6" />
        <path fill="#ffcc82" d="M29 7q0 6 6 6-6 0-6 6 0-6-6-6 6 0 6-6" />
      </svg>
      Quiet Hours
    </Link>
  );
}

const clerkEnabled = Boolean(process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY);

export function SiteNav() {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  if (path === "/tool") return null;
  return (
    <header className="mast">
      <div className="wrap">
        <Wordmark />
        <nav className={open ? "shown" : ""} onClick={() => setOpen(false)}>
          <Link href="/#flow">How it works</Link>
          <Link href="/#teams">Teams</Link>
          <Link href="/evidence" aria-current={path === "/evidence" ? "page" : undefined}>Results</Link>
          <Link href="/lab" aria-current={path === "/lab" ? "page" : undefined}>Lab</Link>
          <Link href="/docs" aria-current={path === "/docs" ? "page" : undefined}>Field guide</Link>
        </nav>
        <div className="navActions">
          {clerkEnabled ? (
            <>
              <Show when="signed-out">
                <SignInButton mode="redirect">
                  <button type="button" className="quietLink navAuthBtn">Sign in</button>
                </SignInButton>
                <SignUpButton mode="redirect">
                  <button type="button" className="pill">Get started <ArrowUpRight size={16} /></button>
                </SignUpButton>
              </Show>
              <Show when="signed-in">
                <Link className="pill" href="/tool">Open workspace <ArrowUpRight size={16} /></Link>
                <UserButton />
              </Show>
            </>
          ) : (
            <Link className="pill" href="/tool">Open workspace <ArrowUpRight size={16} /></Link>
          )}
        </div>
        <button
          className="toggle"
          aria-label="Toggle navigation"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          {open ? <X /> : <Menu />}
        </button>
      </div>
    </header>
  );
}
