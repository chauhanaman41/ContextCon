"use client";

import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { FileText } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { cn } from "@/lib/utils";

export interface DocEntry {
  slug: string;
  title: string;
  filename: string;
  group: string;
  markdown: string;
}

export function DocsViewer({ docs }: { docs: DocEntry[] }) {
  const [selectedSlug, setSelectedSlug] = useState(docs[0]?.slug || "readme");
  const current = docs.find((d) => d.slug === selectedSlug) || docs[0];

  const groups = Array.from(new Set(docs.map((d) => d.group)));

  return (
    <div className="mx-auto grid max-w-7xl gap-6 px-4 py-8 sm:px-6 lg:grid-cols-[260px_1fr]">
      <aside className="space-y-5 lg:sticky lg:top-20 lg:self-start">
        <div>
          <h1 className="text-lg font-semibold tracking-tight">Documentation</h1>
          <p className="text-xs text-muted-foreground">
            Live Markdown sources read directly from the repository.
          </p>
        </div>

        {groups.map((group) => (
          <div key={group} className="space-y-1">
            <div className="px-2 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
              {group}
            </div>
            {docs
              .filter((d) => d.group === group)
              .map((doc) => (
                <button
                  key={doc.slug}
                  type="button"
                  onClick={() => setSelectedSlug(doc.slug)}
                  className={cn(
                    "flex w-full items-center gap-2 rounded-md px-2.5 py-2 text-left text-xs transition-colors",
                    doc.slug === current?.slug
                      ? "bg-accent font-medium text-accent-foreground"
                      : "text-muted-foreground hover:bg-muted hover:text-foreground"
                  )}
                >
                  <FileText className="h-3.5 w-3.5 shrink-0" />
                  <span className="truncate">{doc.title}</span>
                </button>
              ))}
          </div>
        ))}
      </aside>

      <Card className="p-6 sm:p-8">
        {current ? (
          <>
            <div className="mb-4 flex items-center justify-between border-b pb-3">
              <Badge variant="outline" className="font-mono text-[11px]">
                {current.filename}
              </Badge>
              <Badge variant="secondary" className="text-[11px]">
                {current.group}
              </Badge>
            </div>
            <article className="doc-prose max-w-none">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{current.markdown}</ReactMarkdown>
            </article>
          </>
        ) : (
          <p className="text-sm text-muted-foreground">No documentation files found.</p>
        )}
      </Card>
    </div>
  );
}
