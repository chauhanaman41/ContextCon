import fs from "node:fs";
import path from "node:path";
import { DocsViewer, type DocEntry } from "@/components/docs-viewer";

export const dynamic = "force-static";

const DOC_SOURCES: Array<{ slug: string; title: string; filename: string; group: string; bundled: string; relPath: string }> = [
  { slug: "workspace", title: "Workspace guide", filename: "WORKSPACE.md", group: "Start Here", bundled: "src/content/docs/WORKSPACE.md", relPath: "docs/WORKSPACE.md" },
  { slug: "quiet_ai", title: "Quiet AI and MCP", filename: "QUIET_AI.md", group: "Start Here", bundled: "src/content/docs/QUIET_AI.md", relPath: "docs/QUIET_AI.md" },
  { slug: "readme", title: "README", filename: "README.md", group: "Start Here", bundled: "src/content/docs/README.md", relPath: "README.md" },
  { slug: "agents", title: "Build Contract", filename: "AGENTS.md", group: "Start Here", bundled: "src/content/docs/AGENTS.md", relPath: "AGENTS.md" },
  { slug: "meko", title: "Meko Cloud Contract", filename: "docs/MEKO.md", group: "Specifications", bundled: "src/content/docs/MEKO.md", relPath: "docs/MEKO.md" },
  { slug: "prd", title: "Product Requirements", filename: "docs/PRD.md", group: "Specifications", bundled: "src/content/docs/PRD.md", relPath: "docs/PRD.md" },
  { slug: "architecture", title: "Architecture & UI", filename: "docs/ARCHITECTURE.md", group: "Specifications", bundled: "src/content/docs/ARCHITECTURE.md", relPath: "docs/ARCHITECTURE.md" },
  { slug: "tdd", title: "Technical Design", filename: "docs/TDD.md", group: "Specifications", bundled: "src/content/docs/TDD.md", relPath: "docs/TDD.md" },
  { slug: "decisions", title: "ADR Log", filename: "docs/DECISIONS.md", group: "Governance", bundled: "src/content/docs/DECISIONS.md", relPath: "docs/DECISIONS.md" },
  { slug: "demo", title: "Demo Storyboard", filename: "docs/DEMO.md", group: "Governance", bundled: "src/content/docs/DEMO.md", relPath: "docs/DEMO.md" },
];

export default function DocsPage() {
  const uiRoot = process.cwd();
  const repoRoot = path.resolve(uiRoot, "..");
  const docs: DocEntry[] = [];
  for (const item of DOC_SOURCES) {
    const bundledPath = path.join(uiRoot, item.bundled);
    const repoPath = path.join(repoRoot, item.relPath);
    const full = fs.existsSync(bundledPath) ? bundledPath : fs.existsSync(repoPath) ? repoPath : null;
    if (full) {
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
