import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const uiRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const repoRoot = path.resolve(uiRoot, "..");

const pairs = [
  ["docs/QUIET_AI.md", "src/content/docs/QUIET_AI.md"],
  ["README.md", "src/content/docs/README.md"],
  ["AGENTS.md", "src/content/docs/AGENTS.md"],
  ["docs/WORKSPACE.md", "src/content/docs/WORKSPACE.md"],
  ["docs/MEKO.md", "src/content/docs/MEKO.md"],
  ["docs/PRD.md", "src/content/docs/PRD.md"],
  ["docs/ARCHITECTURE.md", "src/content/docs/ARCHITECTURE.md"],
  ["docs/TDD.md", "src/content/docs/TDD.md"],
  ["docs/DECISIONS.md", "src/content/docs/DECISIONS.md"],
  ["docs/DEMO.md", "src/content/docs/DEMO.md"],
  ["reports/seed-101.json", "src/content/samples/seed-101.json"],
  ["data/synthetic/contacts.csv", "src/content/samples/contacts.csv"],
  ["data/synthetic/brand.md", "src/content/samples/brand.md"],
];

let copied = 0;
for (const [srcRel, dstRel] of pairs) {
  const src = path.join(repoRoot, srcRel);
  const dst = path.join(uiRoot, dstRel);
  if (fs.existsSync(src)) {
    fs.mkdirSync(path.dirname(dst), { recursive: true });
    fs.copyFileSync(src, dst);
    copied += 1;
  }
}
console.log(`sync-content: synced ${copied} file(s) into ui/src/content`);
