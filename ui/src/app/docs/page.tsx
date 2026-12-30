import fs from "node:fs";
import path from "node:path";
import { DocsViewer, type DocEntry } from "@/components/docs-viewer";

export const dynamic = "force-dynamic";

const DOC_SOURCES: Array<{ slug: string; title: string; filename: string; group: string; relPath: string }> = [
  { slug: "workspace", title: "Workspace guide", filename:"WORKSPACE.md", group:"Start Here",relPath:"docs/WORKSPACE.md" },
  { slug: "readme", title: "README", filename: "README.md", group: "Start Here", relPath: "README.md" },
  { slug: "agents", title: "Build Contract", filename: "AGENTS.md", group: "Start Here", relPath: "AGENTS.md" },
  { slug: "meko", title: "Meko Cloud Contract", filename: "docs/MEKO.md", group: "Specifications", relPath: "docs/MEKO.md" },
  { slug: "prd", title: "Product Requirements", filename: "docs/PRD.md", group: "Specifications", relPath: "docs/PRD.md" },
  { slug: "architecture", title: "Architecture & UI", filename: "docs/ARCHITECTURE.md", group: "Specifications", relPath: "docs/ARCHITECTURE.md" },
  { slug: "tdd", title: "Technical Design", filename: "docs/TDD.md", group: "Specifications", relPath: "docs/TDD.md" },
  { slug: "decisions", title: "ADR Log", filename: "docs/DECISIONS.md", group: "Governance", relPath: "docs/DECISIONS.md" },
  { slug: "demo", title: "Demo Storyboard", filename: "docs/DEMO.md", group: "Governance", relPath: "docs/DEMO.md" },
];

export default function DocsPage() {
  const repoRoot = path.resolve(process.cwd(), "..");
  const docs: DocEntry[] = [];
  for (const item of DOC_SOURCES) {
    const full = path.join(repoRoot, item.relPath);
    if (fs.existsSync(full)) {
      docs.push({
        slug: item.slug,
        title: item.title,
        filename: item.filename,
        group: item.group,
        markdown: fs.readFileSync(full, "utf8"),
      });
    }
  }
  return <DocsViewer docs={docs} />;
}
