"use client";

import { useMemo, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { ArrowLeft, ArrowRight, Check, Copy, FileText, Search } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export interface DocEntry {
  slug: string;
  title: string;
  filename: string;
  group: string;
  markdown: string;
}

function estimateReadMinutes(markdown: string): number {
  const words = markdown.trim().split(/\s+/).filter(Boolean).length;
  return Math.max(1, Math.round(words / 220));
}

export function DocsViewer({ docs }: { docs: DocEntry[] }) {
  const [selectedSlug, setSelectedSlug] = useState(docs[0]?.slug || "readme");
  const [query, setQuery] = useState("");
  const [copied, setCopied] = useState(false);
  const articleTopRef = useRef<HTMLDivElement>(null);

  const currentIndex = Math.max(
    0,
    docs.findIndex((d) => d.slug === selectedSlug)
  );
  const current = docs[currentIndex] || docs[0];
  const prevDoc = currentIndex > 0 ? docs[currentIndex - 1] : null;
  const nextDoc = currentIndex < docs.length - 1 ? docs[currentIndex + 1] : null;

  const filteredDocs = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return docs;
    return docs.filter(
      (d) =>
        d.title.toLowerCase().includes(q) ||
        d.filename.toLowerCase().includes(q) ||
        d.group.toLowerCase().includes(q)
    );
  }, [docs, query]);

  const groups = useMemo(
    () => Array.from(new Set(filteredDocs.map((d) => d.group))),
    [filteredDocs]
  );

  function selectDoc(slug: string) {
    setSelectedSlug(slug);
    setCopied(false);
    articleTopRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  async function handleCopy() {
    if (!current) return;
    try {
      await navigator.clipboard.writeText(current.markdown);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard may be blocked in restricted browser contexts.
    }
  }

  return (
    <div className="docs-shell">
      <div className="docs-layout">
        {/* Desktop sticky sidebar */}
        <aside className="docs-sidebar hidden lg:flex lg:flex-col">
          <div className="mb-4">
            <div className="kicker mb-2">
              <span className="line" />
              DOCUMENTATION
            </div>
            <h1 className="docs-sidebar-title">Field guide</h1>
            <p className="mt-1 text-xs leading-5 text-muted-foreground">
              Setup guides, campaign rules and technical references.
            </p>
          </div>

          <div className="relative mb-4">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter docs..."
              aria-label="Filter documentation"
              className="h-9 w-full rounded-lg border bg-white pl-8 pr-3 text-xs text-foreground outline-none transition-colors placeholder:text-muted-foreground focus:border-primary focus:ring-2 focus:ring-primary/15"
            />
          </div>

          <nav className="flex-1 space-y-5 overflow-y-auto pr-1" aria-label="Documentation navigation">
            {groups.length === 0 ? (
              <p className="px-2 text-xs text-muted-foreground">No matching documents.</p>
            ) : (
              groups.map((group) => (
                <div key={group} className="space-y-1">
                  <div className="px-2.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
                    {group}
                  </div>
                  {filteredDocs
                    .filter((d) => d.group === group)
                    .map((doc) => {
                      const active = doc.slug === current?.slug;
                      return (
                        <button
                          key={doc.slug}
                          type="button"
                          onClick={() => selectDoc(doc.slug)}
                          aria-current={active ? "page" : undefined}
                          className={cn(
                            "group flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] transition-all duration-150",
                            active
                              ? "bg-[#194f41] font-medium text-white shadow-sm"
                              : "text-foreground/75 hover:bg-[#e8efe5] hover:text-[#122f29]"
                          )}
                        >
                          <FileText
                            className={cn(
                              "h-3.5 w-3.5 shrink-0 transition-transform duration-150 group-hover:scale-105",
                              active ? "text-[#c2dda8]" : "text-muted-foreground"
                            )}
                          />
                          <span className="truncate">{doc.title}</span>
                        </button>
                      );
                    })}
                </div>
              ))
            )}
          </nav>
        </aside>

        {/* Mobile / tablet compact doc bar */}
        <div className="lg:hidden">
          <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
            <div>
              <div className="kicker mb-1">
                <span className="line" />
                FIELD GUIDE
              </div>
              <h1 className="docs-sidebar-title">Documentation</h1>
            </div>
            <select
              value={current?.slug || ""}
              onChange={(e) => selectDoc(e.target.value)}
              aria-label="Select document"
              className="h-9 max-w-full rounded-lg border bg-white px-3 text-xs font-medium text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/15"
            >
              {docs.map((doc) => (
                <option key={doc.slug} value={doc.slug}>
                  {doc.group} — {doc.title}
                </option>
              ))}
            </select>
          </div>
          <div className="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-2">
            {docs.map((doc) => {
              const active = doc.slug === current?.slug;
              return (
                <button
                  key={doc.slug}
                  type="button"
                  onClick={() => selectDoc(doc.slug)}
                  className={cn(
                    "shrink-0 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors duration-150",
                    active
                      ? "border-[#194f41] bg-[#194f41] text-white"
                      : "border-[#d4ddce] bg-white text-foreground/80 hover:bg-[#e8efe5]"
                  )}
                >
                  {doc.title}
                </button>
              );
            })}
          </div>
        </div>

        {/* Main reading column (min-w-0 prevents wide tables/code from overflowing viewport) */}
        <section ref={articleTopRef} className="min-w-0 scroll-mt-24">
          <div className="docs-card min-w-0 overflow-hidden">
            {current ? (
              <div key={current.slug} className="doc-fade-in">
                <header className="mb-6 flex flex-wrap items-start justify-between gap-4 border-b border-[#dde3db] pb-5">
                  <div className="min-w-0 space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="secondary" className="bg-[#e8efe5] text-[11px] font-medium text-[#194f41]">
                        {current.group}
                      </Badge>
                      <Badge variant="outline" className="max-w-full truncate font-mono text-[11px] text-muted-foreground">
                        {current.filename}
                      </Badge>
                      <span className="text-[11px] text-muted-foreground">
                        {estimateReadMinutes(current.markdown)} min read
                      </span>
                    </div>
                    <h2 className="docs-article-title">{current.title}</h2>
                  </div>

                  <button
                    type="button"
                    onClick={handleCopy}
                    className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-[#d4ddce] bg-[#faf9f4] px-3 py-1.5 text-xs font-medium text-[#122f29] transition-all duration-150 hover:border-[#194f41] hover:bg-[#e8efe5]"
                  >
                    {copied ? (
                      <>
                        <Check className="h-3.5 w-3.5 text-[#195849]" />
                        Copied
                      </>
                    ) : (
                      <>
                        <Copy className="h-3.5 w-3.5" />
                        Copy Markdown
                      </>
                    )}
                  </button>
                </header>

                <article className="doc-prose min-w-0 max-w-none">
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    components={{
                      table: ({ children, ...props }) => (
                        <div className="doc-table-wrap">
                          <table {...props}>{children}</table>
                        </div>
                      ),
                    }}
                  >
                    {current.markdown}
                  </ReactMarkdown>
                </article>

                <footer className="mt-10 grid gap-3 border-t border-[#dde3db] pt-6 sm:grid-cols-2">
                  {prevDoc ? (
                    <button
                      type="button"
                      onClick={() => selectDoc(prevDoc.slug)}
                      className="group flex items-center gap-3 rounded-xl border border-[#dde3db] bg-[#faf9f4] p-3.5 text-left transition-all duration-150 hover:border-[#195849] hover:bg-[#eef4ec]"
                    >
                      <ArrowLeft className="h-4 w-4 shrink-0 text-[#195849] transition-transform duration-150 group-hover:-translate-x-0.5" />
                      <div className="min-w-0">
                        <div className="text-[11px] text-muted-foreground">Previous</div>
                        <div className="truncate text-sm font-medium text-[#122f29]">{prevDoc.title}</div>
                      </div>
                    </button>
                  ) : (
                    <div />
                  )}

                  {nextDoc ? (
                    <button
                      type="button"
                      onClick={() => selectDoc(nextDoc.slug)}
                      className="group flex items-center justify-end gap-3 rounded-xl border border-[#dde3db] bg-[#faf9f4] p-3.5 text-right transition-all duration-150 hover:border-[#195849] hover:bg-[#eef4ec]"
                    >
                      <div className="min-w-0">
                        <div className="text-[11px] text-muted-foreground">Next</div>
                        <div className="truncate text-sm font-medium text-[#122f29]">{nextDoc.title}</div>
                      </div>
                      <ArrowRight className="h-4 w-4 shrink-0 text-[#195849] transition-transform duration-150 group-hover:translate-x-0.5" />
                    </button>
                  ) : (
                    <div />
                  )}
                </footer>
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">No documentation files found.</p>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
