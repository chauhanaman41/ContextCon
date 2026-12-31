"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { BookOpen, Compass, FileText, History, Plus, Search, Settings, Sparkles, X } from "lucide-react";
import { usePrefs } from "./prefs-provider";
import { APP_MAP_SECTIONS, GLOSSARY, HELP_ARTICLES } from "@/lib/help-content";
import { fuzzyMatch } from "@/lib/format";

type ResultItem = {
  id: string;
  group: string;
  title: string;
  detail: string;
  run: () => void;
};

function highlightMatch(text: string, query: string) {
  const q = query.trim();
  if (!q) return text;
  const idx = text.toLowerCase().indexOf(q.toLowerCase());
  if (idx < 0) return text;
  return (
    <>
      {text.slice(0, idx)}
      <mark className="qh-mark">{text.slice(idx, idx + q.length)}</mark>
      {text.slice(idx + q.length)}
    </>
  );
}

export function CommandPalette() {
  const router = useRouter();
  const {
    searchOpen,
    setSearchOpen,
    prefs,
    addRecentSearch,
    extraRecords,
    openHelp,
    setSettingsOpen,
    setTourOpen,
    updatePrefs,
  } = usePrefs();
  const [query, setQuery] = useState("");
  const [activeIdx, setActiveIdx] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (searchOpen) {
      setQuery("");
      setActiveIdx(0);
      setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [searchOpen]);

  const allItems = useMemo<ResultItem[]>(() => {
    const go = (href: string) => {
      setSearchOpen(false);
      router.push(href);
    };
    const pages: ResultItem[] = APP_MAP_SECTIONS.flatMap((s) =>
      s.items.map((it) => ({
        id: "page:" + it.href,
        group: "Pages & tools",
        title: it.name,
        detail: `${it.role} · ${it.desc}`,
        run: () => go(it.href),
      }))
    );
    const records: ResultItem[] = extraRecords.map((r) => ({
      id: "rec:" + r.id,
      group: "Workspace records",
      title: r.label,
      detail: r.detail,
      run: () => {
        setSearchOpen(false);
        if (r.onSelect) r.onSelect();
        else if (r.href) router.push(r.href);
      },
    }));
    const articles: ResultItem[] = HELP_ARTICLES.map((a) => ({
      id: "help:" + a.id,
      group: "Help articles",
      title: a.title,
      detail: a.summary,
      run: () => {
        setSearchOpen(false);
        openHelp("articles");
      },
    }));
    const terms: ResultItem[] = GLOSSARY.map((g) => ({
      id: "term:" + g.term,
      group: "Glossary",
      title: g.term,
      detail: g.plain,
      run: () => {
        setSearchOpen(false);
        openHelp("glossary");
      },
    }));
    const actions: ResultItem[] = [
      { id: "act:tour", group: "Quick actions", title: "Start guided tour", detail: "Interactive step-by-step walkthrough", run: () => { setSearchOpen(false); setTourOpen(true); } },
      { id: "act:settings", group: "Quick actions", title: "Open display & language settings", detail: "Theme, text size, date format and presets", run: () => { setSearchOpen(false); setSettingsOpen(true); } },
      { id: "act:dark", group: "Quick actions", title: prefs.theme === "dark" ? "Switch to light theme" : "Switch to dark theme", detail: "Change colour contrast mode", run: () => { updatePrefs({ theme: prefs.theme === "dark" ? "light" : "dark" }); setSearchOpen(false); } },
      { id: "act:practice", group: "Quick actions", title: "Create sample account in Practice mode", detail: "Open sandbox with zero risk", run: () => go("/practice?action=new") },
    ];
    return [...records, ...pages, ...actions, ...articles, ...terms];
  }, [extraRecords, openHelp, prefs.theme, router, setSearchOpen, setSettingsOpen, setTourOpen, updatePrefs]);

  const filtered = useMemo(() => {
    const q = query.trim();
    if (!q) return allItems.slice(0, 14);
    return allItems.filter((it) => fuzzyMatch(`${it.title} ${it.detail} ${it.group}`, q)).slice(0, 24);
  }, [allItems, query]);

  const groups = useMemo(() => Array.from(new Set(filtered.map((f) => f.group))), [filtered]);

  if (!searchOpen) return null;

  function runItem(item: ResultItem) {
    if (query.trim()) addRecentSearch(query.trim());
    item.run();
  }

  return (
    <div
      className="qh-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Global search"
      onClick={(e) => { if (e.target === e.currentTarget) setSearchOpen(false); }}
    >
      <div className="qh-palette doc-fade-in">
        <div className="qh-palette-head">
          <Search size={18} aria-hidden />
          <input
            ref={inputRef}
            type="search"
            value={query}
            onChange={(e) => { setQuery(e.target.value); setActiveIdx(0); }}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") { e.preventDefault(); setActiveIdx((i) => Math.min(filtered.length - 1, i + 1)); }
              else if (e.key === "ArrowUp") { e.preventDefault(); setActiveIdx((i) => Math.max(0, i - 1)); }
              else if (e.key === "Enter" && filtered[activeIdx]) { e.preventDefault(); runItem(filtered[activeIdx]); }
            }}
            placeholder="Search pages, accounts, help articles, glossary or actions…"
            aria-label="Search across Quiet Hours"
          />
          <button type="button" className="iconBtn" aria-label="Close search" onClick={() => setSearchOpen(false)}>
            <X size={16} />
          </button>
        </div>

        {!query && prefs.recentSearches.length > 0 && (
          <div className="qh-palette-recent">
            <small><History size={12} /> Recent searches</small>
            <div className="chipRow">
              {prefs.recentSearches.map((rs) => (
                <button key={rs} type="button" className="chipBtn" onClick={() => setQuery(rs)}>{rs}</button>
              ))}
            </div>
          </div>
        )}

        <div className="qh-palette-body">
          {filtered.length === 0 ? (
            <div className="qh-empty-mini">
              <p>No matches for “{query}”. Try a simpler word or check spelling.</p>
              <div className="chipRow">
                <button type="button" className="chipBtn" onClick={() => { setSearchOpen(false); router.push("/practice?action=new"); }}>
                  <Plus size={13} /> Add record in Practice mode
                </button>
                <button type="button" className="chipBtn" onClick={() => { setSearchOpen(false); openHelp("articles"); }}>
                  <BookOpen size={13} /> Browse Help Centre
                </button>
              </div>
            </div>
          ) : (
            groups.map((g) => (
              <div key={g} className="qh-palette-group">
                <div className="qh-palette-glabel">{g}</div>
                {filtered
                  .filter((f) => f.group === g)
                  .map((item) => {
                    const idx = filtered.indexOf(item);
                    const Icon =
                      g === "Pages & tools" ? Compass :
                      g === "Help articles" ? BookOpen :
                      g === "Glossary" ? FileText :
                      g === "Quick actions" ? Sparkles : Settings;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        className={"qh-palette-item" + (idx === activeIdx ? " active" : "")}
                        onMouseEnter={() => setActiveIdx(idx)}
                        onClick={() => runItem(item)}
                      >
                        <Icon size={16} aria-hidden />
                        <div>
                          <b>{highlightMatch(item.title, query)}</b>
                          <small>{highlightMatch(item.detail, query)}</small>
                        </div>
                      </button>
                    );
                  })}
              </div>
            ))
          )}
        </div>
        <div className="qh-palette-foot">
          <span>↑↓ Navigate · Enter Open · Esc Close</span>
          <span>{filtered.length} result(s)</span>
        </div>
      </div>
    </div>
  );
}
