import { existsSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";

const SAMPLES: Record<string, { bundled: string; path: string; type: string }> = {
  report: { bundled: "src/content/samples/seed-101.json", path: "reports/seed-101.json", type: "application/json" },
  contacts: { bundled: "src/content/samples/contacts.csv", path: "data/synthetic/contacts.csv", type: "text/csv; charset=utf-8" },
  brand: { bundled: "src/content/samples/brand.md", path: "data/synthetic/brand.md", type: "text/markdown; charset=utf-8" },
};

// Emit each attachment at build time, before serverless file tracing.
export const dynamic = "force-static";
export const dynamicParams = false;
export function generateStaticParams() {
  return Object.keys(SAMPLES).map(name => ({ name }));
}

export async function GET(_: Request, context: { params: Promise<{ name: string }> }) {
  const { name } = await context.params;
  if (!Object.hasOwn(SAMPLES, name)) return new Response(null, { status: 404 });
  const entry = SAMPLES[name];
  if (!entry) return new Response(null, { status: 404 });
  const bundled = resolve(process.cwd(), entry.bundled);
  const fallback = resolve(process.cwd(), "..", entry.path);
  const target = existsSync(bundled) ? bundled : fallback;
  const body = await readFile(target, "utf8");
  return new Response(body, {
    headers: {
      "Content-Type": entry.type,
      "Content-Disposition": "attachment; filename=" + entry.path.split("/").pop(),
    },
  });
}
