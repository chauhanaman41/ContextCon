import {readFile} from "node:fs/promises";
import {resolve} from "node:path";

const SAMPLES: Record<string, { path: string; type: string }> = {
 report: { path: "reports/seed-101.json", type: "application/json" },
 contacts: { path: "data/synthetic/contacts.csv", type: "text/csv; charset=utf-8" },
 brand: { path: "data/synthetic/brand.md", type: "text/markdown; charset=utf-8" },
};

export async function GET(_:Request,context:{params:Promise<{name:string}>}){
 const {name}=await context.params;
 const entry=SAMPLES[name];
 if(!entry)return new Response(null,{status:404});
 const body=await readFile(resolve(process.cwd(),"..",entry.path),"utf8");
 return new Response(body,{headers:{"Content-Type":entry.type,"Content-Disposition":"attachment; filename="+entry.path.split("/").pop()}})
}
