// Run against local Next + FastAPI or the verified hosted project and a development Clerk instance only.

import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { chromium, expect } from "@playwright/test";
import { clerkSetup, clerk, setupClerkTestingToken } from "@clerk/testing/playwright";
import { createClerkClient } from "@clerk/backend";

const { NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY: publishableKey, CLERK_SECRET_KEY: secretKey } = process.env;
assert(process.argv.includes("--confirm-live") && secretKey?.startsWith("sk_test_") && publishableKey?.startsWith("pk_test_"));
const baseURL = process.argv.includes("--hosted") ? "https://quiet-hours-self.vercel.app" : "http://localhost:3000";
const created = [];
const client = createClerkClient({ secretKey, publishableKey });
const browser = await chromium.launch({channel:"chrome"});
const errors = [];
const visible = async locator => {
  try { await expect(locator).toBeVisible({timeout: 135000}); }
  catch (error) {
    const page = locator.page();
    console.error("Missing", locator.toString(), "alert", (await page.locator('[role="alert"]').first().textContent({timeout:500}).catch(()=>"none"))?.slice(0,110), String(error.message).slice(0,220));
    throw error;
  }
};
async function user(firstName) {
  const emailAddress = "qh" + randomUUID().slice(0,8) + "+clerk_test@example.com";
  const account = await client.users.createUser({emailAddress:[emailAddress], firstName, lastName:"Test", skipPasswordRequirement:true});
  created.push(account.id);
  const page = await (await browser.newContext({baseURL})).newPage();
  page.setDefaultTimeout(30000);
  if(process.argv.includes("--design")) page.on("console",message=>{
    if(message.type()==="error") console.log(message.text().split("\n")[0].slice(0,110));
  });
  page.on("pageerror", e => errors.push(e.name));
  page.on("response", r => {
    if (r.url().includes("/api/proxy/workspace") && r.status() >= 400)
      console.log(firstName, "workspace response", r.status());
  });
  await setupClerkTestingToken({page});
  await page.goto("/",{waitUntil:"domcontentloaded", timeout:60000});
  await clerk.signIn({page,emailAddress});
  await page.evaluate(() => {
    sessionStorage.setItem("qh-role","sales");
    sessionStorage.setItem("qh-name","Previous account");
    sessionStorage.setItem("qh-workspace-id","ws_old");
  });
  return {page, emailAddress};
}
// Synthetic experiment. No latent trait or outcome RNG enters the CRM input or model.
import {trial} from "./paired-model.mjs";
import {mkdirSync,existsSync,writeFileSync} from "node:fs";
const only=process.argv.find(arg=>arg.startsWith("--seed="));
const full=process.argv.includes("--full");
const folder=full||process.argv.includes("--evaluation")?"../reports/full":"../reports";
mkdirSync(folder,{recursive:true});
const seeds=full?Array.from({length:20},(_,i)=>101+i).filter(n=>!existsSync(folder+"/paired-"+n+".json")):only?[Number(only.slice(7))]:[101,202,303];
assert(seeds.every(n=>Number.isSafeInteger(n)&&n>=0));
if(process.argv.includes("--evaluation")){
  assert(only&&!full&&seeds[0]>=101&&seeds[0]<=120);
  assert(!existsSync(folder+"/paired-"+seeds[0]+".json"),"A completed seed cannot be overwritten");
}
async function paired(page,seed){
  const {ids,population,eligible,holdout,csv,converted}=trial(seed);
  await page.goto("/tool",{waitUntil:"domcontentloaded",timeout:90000});
  try{await visible(page.locator(".stats"))}
  catch{
    await page.reload({waitUntil:"domcontentloaded",timeout:90000});
    await visible(page.locator(".stats"));
  }
  let revision=0;
  async function command(role,action,extra={}) {
    const job=["plan","results","accept"].includes(action);
    const payload={role,action,revision,...extra};
    const requestKey=randomUUID();
    const response=await page.request.post("/api/proxy/workspace"+(job?"/jobs":""),{
      headers:{Origin:baseURL,"Idempotency-Key":requestKey},data:payload,timeout:60000
    });
    assert.equal(response.status(),job?202:200,action+" "+response.status());
    let data=await response.json();
    if(job){
      if(process.argv.includes("--check-retry")){
        const repeat=await page.request.post("/api/proxy/workspace/jobs",{
          headers:{Origin:baseURL,"Idempotency-Key":requestKey},data:payload,timeout:60000});
        assert.equal(repeat.status(),202);
        assert.equal((await repeat.json()).job_id,data.job_id);
        const conflict=await page.request.post("/api/proxy/workspace/jobs",{
          headers:{Origin:baseURL,"Idempotency-Key":requestKey},data:{...payload,revision:revision+1},timeout:60000});
        assert.equal(conflict.status(),409);
        console.log(action,"retry and conflict verified");
      }
      const deadline=Date.now()+900000;
      while(["queued","running"].includes(data.status)){
        assert(Date.now()<deadline,"job timeout");
        await new Promise(resolve=>setTimeout(resolve,5000));
        const poll=await page.request.get("/api/proxy/workspace/jobs/"+data.job_id,{timeout:60000})
          .catch(error=>{if(error.name!=="TimeoutError")throw error;});
        if(!poll || [502,503,504].includes(poll.status()))continue;
        assert.equal(poll.status(),200,"poll "+poll.status());
        data=await poll.json();
      }
      assert.equal(data.status,"completed",data.error);
      data=data.result;
    }
    assert.equal(data.revision,++revision);
    console.log(role,action,revision);
    return data;
  }

  await command("operations","policy",{policy:{cap:2,channels:["email","in_app_badge"],passage:"Never invent discounts or SLA numbers."}});
  const summaries=[];
  let frozen,alternatives;
  for(const cycle of [1,2]){
    await command("operations","import",{csv});
    const {plan,trace,brief}=await command("lifecycle","plan");
    assert(trace.some(t=>t.agent==="context"),"Requires shared context deployment");
    if(!frozen){
      frozen=plan;
      assert.equal(Object.keys(plan).length,eligible.length-holdout.size);
      alternatives=Object.groupBy(Object.values(plan),r=>r.stage);
      for(const stage in alternatives)alternatives[stage]=[...new Set(alternatives[stage].map(x=>x.message))];
    }
    for(const [k,v] of Object.entries(plan)){
      assert(!holdout.has(k)&&eligible.some(p=>p.id===k&&p.preferred===v.channel));
    }
    await command("lifecycle","approve");
    await command("lifecycle","export");
    let won=0,control=0,untreated=0,changed=0,assigned=0;
    const outcomes=["account,converted"];
    for(const p of eligible){
      const k=p.id;
      if(holdout.has(k)){untreated+=+converted(p,null,cycle,[]);continue}
      // The paired comparison is confined to the activation group. Both use
      // identical frozen alternatives, customer traits and cycle-specific noise.
      const alt=alternatives[p.stage],msg=plan[k]?.message;
      const yes=converted(p,msg,cycle,alt);
      if(msg)outcomes.push(k+","+(yes?"yes":"no"));
      if(p.stage!=="activation")continue;
      if(brief.approved_preferences?.activation)assert(!msg||alt.includes(msg));
      won+=+yes;control+=+converted(p,frozen[k].message,cycle,alt);
      assigned++;changed+=+(msg!==frozen[k].message);
    }
    const {evidence}=await command("lifecycle","results",{csv:outcomes.join("\n")});
    const approved=[];
    for(const [stage,ev] of Object.entries(evidence)){
      if(ev.status==="pending"&&cycle===1){
        await command("lifecycle","accept",{stage});approved.push(stage);
      }
    }
    summaries.push({cycle,activation:assigned,planned:Object.keys(plan).length,withheld:Object.keys(frozen).length-Object.keys(plan).length,
      holdout:holdout.size,holdoutConversions:untreated,activationConversions:won,repeatBaseline:control,changed,
      activationEvidence:evidence.activation,approved,
      assignment:population.filter(p=>p.stage==="activation").map(p=>!frozen[p.id]?"-":!plan[p.id]?"x":plan[p.id].variant).join(""),
      variants:[0,1].map(i=>Object.values(plan).find(r=>r.stage==="activation"&&r.variant===i)?.message||null),priority:brief.priority,reason:brief.lesson_effect||null,
      memory:trace.filter(t=>t.agent==="context"||t.lesson).map(({agent,input,lesson})=>({agent,digest:lesson||input})),
      templates:[...new Set(Object.values(plan).filter(r=>r.stage==="activation").map(r=>r.message))]});
    console.log(seed,cycle,assigned,won,control,changed,approved);
  }
  return {seed,cohort:ids.length,eligible:eligible.length,cycles:summaries};
}
try{
 await clerkSetup({publishableKey,secretKey});
 const queue=[...seeds];
 async function worker(){
 while(queue.length){
  const seed=queue.shift();
  try{
  const {page}=await user("Experiment");
  try{
   const record=await paired(page,seed);
   writeFileSync(folder+"/paired-"+seed+".json",JSON.stringify(record,null,2)+"\n")
  }finally{await page.context().close()}
  console.log("completed",seed);
  }catch(error){console.error("failed",seed,error.name,error.message.split("\n")[0].slice(0,135));process.exitCode=1}
 }
 }
 await Promise.all(Array.from({length:full?3:1},worker))
}catch(e){console.error(e.name,e.message.split("\n")[0].slice(0,130));process.exitCode=1}
finally{await browser.close();for(const id of created)await client.users.deleteUser(id);console.log("Test identities removed",created.length)}
