import {readFile} from "node:fs/promises";
import {resolve} from "node:path";
export async function GET(_:Request,context:{params:Promise<{name:string}>}){
 const {name}=await context.params;
 const file=name==="report"?"reports/seed-101.json":name==="contacts"?"data/synthetic/contacts.csv":null;
 if(!file)return new Response(null,{status:404});
 const body=await readFile(resolve(process.cwd(),"..",file),"utf8");
 return new Response(body,{headers:{"Content-Type":name==="report"?"application/json":"text/csv","Content-Disposition":"attachment; filename="+file.split("/").pop()}})
}
