import assert from "node:assert/strict";
import {randomUUID} from "node:crypto";
import {expect} from "@playwright/test";
import {writeFileSync} from "node:fs";

export async function matrix(owner,user,origin){
  const root="/api/proxy/workspace";
  const headers=()=>({Origin:origin,"Idempotency-Key":randomUUID()});
  const me=await owner.request.get(root+"/me",{maxRetries:2,timeout:120000});
  assert.equal(me.status(),200);
  const workspace=(await me.json()).workspace_id;
  const records=[];
  const permissions={operations:["policy","import"],support:["hold","resolve"],
    sales:["protect","release"],privacy:["optout","delete"],
    lifecycle:["plan","approve","export","results","reject","accept","withdraw"]};
  let denials=0;
  const denialChecks=[];
  const pages={};
  let page,role,revision=0;
  const fetchState=async()=>{
    const r=await page.request.get(root+"?role="+role+"&workspace_id="+workspace,{maxRetries:2});
    assert.equal(r.status(),200);
    return r.json();
  };

  async function enter(next){
    role=next;
    const guest=await user("Member");
    page=guest.page;
    const invitation=await owner.request.post(root+"/invites?workspace_id="+workspace,
      {headers:headers(),data:{email:guest.emailAddress,roles:[role]}});
    assert.equal(invitation.status(),201);
    const accepted=await page.request.post(root+"/invites/accept",{maxRetries:2,headers:headers(),data:{token:(await invitation.json()).invite_token}});
    if(accepted.status()!==200){
      const membership=await page.request.get(root+"/me?workspace_id="+workspace,{maxRetries:2});
      assert.equal(membership.status(),200,"accept "+accepted.status());
      assert.deepEqual((await membership.json()).roles,[role]);
    }
    console.log(role,"joined");
    await page.goto("/tool?workspace_id="+workspace,{waitUntil:"domcontentloaded"});
    await expect(page.locator(".stats")).toBeVisible({timeout:135000}).catch(async err=>{
      console.log(role,"missing stats",await page.locator("h1").allTextContents(),(await page.locator("[role=alert]").allTextContents()).map(s=>s.slice(0,80)));
      throw err
    });
    const state=await fetchState();
    assert.equal(state.revision,revision);
    await expect(page.locator(".railRoleBtn")).toHaveCount(0);
    const forbidden=await page.request.get(root+"?workspace_id="+workspace+"&role="+(role==="privacy"?"sales":"privacy"));
    assert.equal(forbidden.status(),403);
    await page.getByLabel("Open Quiet AI").click();
    await expect(page.locator(".qaBox section>small").first()).toContainText(role.toUpperCase());
    pages[role]=page;
    if(process.argv.includes("--boundaries")){
      const guestPage=page;
      const assigned=role;
      const initialRevision=revision;
      const check=async()=>{
        const monitor=await guestPage.request.get(root+"/monitor?workspace_id="+workspace);
        assert.equal(monitor.status(),403);
        for(const [other,actions] of Object.entries(permissions)){
          if(other===assigned)continue;
          for(const action of actions){
            const path=["plan","accept","results"].includes(action)?"/jobs":"";
            const reply=await guestPage.request.post(root+path+"?workspace_id="+workspace,{
              headers:headers(),data:{role:other,revision:initialRevision,action}});
            assert.equal(reply.status(),403,assigned+" was not denied "+action+" ("+reply.status()+")");
            denials++;
          }
        }
      };
      denialChecks.push(check().then(()=>null,e=>e));
    }
    console.log("Isolated",role);
  }
  async function run(action,question,{account,csv}={}){
    const start=Date.now();
    if(account)await page.getByLabel("Account context").selectOption(account);
    const ask=page.getByLabel("Ask Quiet AI");
    const task=page.locator(".qaTask");
    const button=task.locator(".pill");
    for(let attempt=1;attempt<=3;attempt++){
      console.log("Request",action,attempt);
      const count=await page.locator(".qaBox article").count();
      await ask.fill(question);
      await page.getByLabel("Send question").click();
      await page.waitForFunction(n=>document.querySelectorAll(".qaBox article").length>n||
        document.querySelector(".qaBox [role=alert]"),count,{timeout:120000});
      if(await button.count())break;
      const error=await page.locator(".qaBox [role=alert]").allTextContents();
      console.log(action,"proposal missing",error,(await page.locator(".qaBox article p").last().textContent({timeout:1000}).catch(()=>"")).slice(0,140));
      if(!error.length||attempt===3)throw Error("No review card "+action);
      assert.equal((await fetchState()).revision,revision);
      await page.waitForTimeout(5000*attempt);
    }
    await expect(button).toHaveText(/^Review /);
    if(action==="policy")await task.locator("textarea").fill("Never invent discounts or SLA numbers.");
    if(csv)await task.locator('input[type=file]').setInputFiles({name:"test.csv",mimeType:"text/csv",buffer:Buffer.from(csv)});
    if(action==="hold"&&process.argv.includes("--boundaries")){
      await page.getByLabel("Account context").selectOption("TEST101");
      await expect(button).toHaveCount(0);
      await page.getByLabel("Account context").selectOption(account);
      await expect(button).toHaveText(/^Review /);
    }
    if(action==="delete"){
      assert(await button.isDisabled());
      await task.getByLabel(/Type .* to confirm/).fill(account);
    }
    await button.click();
    await expect(button).toHaveText(/^Confirm /);
    assert.equal((await fetchState()).revision,revision);
    const mutation=page.waitForRequest(r=>r.method()==="POST"&&[root,root+"/jobs"].includes(new URL(r.url()).pathname),{timeout:60000});
    const file=action==="export"?page.waitForEvent("download",{timeout:90000}):null;
    await button.click();
    const request=await mutation;
    assert.equal(request.postDataJSON().action,action);
    assert.equal(request.postDataJSON().role,role);
    if(file)assert.equal(await (await file).failure(),null);
    await page.waitForFunction(()=>!document.querySelector(".qaTask")||document.querySelector(".qaTask [role=alert]"),null,{timeout:900000});
    if(await task.count())throw Error(action+" failed: "+(await page.locator(".qaBox").innerText()).slice(-170));
    const state=await fetchState();
    if(action==="results")console.log("pending",Object.keys(state.evidence).filter(key=>state.evidence[key].status==="pending"));
    assert.equal(state.revision,++revision);
    records.push({role,action,revision,elapsedMs:Date.now()-start});
    console.log("Confirmed",role,action,revision);
    return state;
  }
  await enter("operations");
  assert.equal((await run("policy","Set contact limit to 3")).policy.cap,3);
  const csv=["account,stage,preferred,contacts,consent,ticket,owner",...Array.from({length:162},(_,i)=>
    "TEST"+(100+i)+","+(i<80?"activation":"expansion")+",email,0,yes,none,direct")].join("\n");
  assert.equal((await run("import","Import CRM snapshot",{csv})).rows.length,162);
  const one={account:"TEST100"};
  await enter("support");
  const first=s=>s.rows.find(r=>r.account===one.account);
  assert.equal(first(await run("hold","Place a support hold",one)).ticket,"P1");
  assert.equal(first(await run("resolve","Resolve this hold",one)).ticket,"resolved");
  await enter("sales");
  assert.equal(first(await run("protect","Protect this account",one)).owner,"sales");
  assert.equal(first(await run("release","Release this account",one)).owner,"direct");
  await enter("privacy");
  assert.equal(first(await run("optout","Opt out this account",one)).consent,"no");
  assert(!(await run("delete","Delete account",{account:"TEST101"})).rows.some(r=>r.account==="TEST101"));
  await enter("lifecycle");
  const draft=await run("plan","Draft a campaign");
  assert.equal(Object.keys(draft.plan).length,160);
  assert(!draft.plan.TEST100&&!draft.plan.TEST101);
  assert.equal((await run("approve","Approve plan")).status,"approved");
  const {plan}=await run("export","Export plan");
  // Force two pending reviews only for UI branch coverage. Never use for lift.
  const outcomes=["account,converted",...Object.entries(plan).map(([id,r])=>id+","+(r.variant?"no":"yes"))].join("\n");
  assert.equal((await run("results","Upload outcomes",{csv:outcomes})).status,"measured");
  assert.equal((await run("reject","Reject expansion lesson")).evidence.expansion.status,"rejected");
  assert.equal((await run("accept","Approve activation lesson")).lessons.activation,0);
  assert.equal((await run("withdraw","Withdraw activation lesson")).lessons.activation,undefined);
  assert.equal(new Set(records.map(x=>x.action)).size,15);
  if(process.argv.includes("--boundaries")){
    for(const failure of await Promise.all(denialChecks))if(failure)throw failure;
    assert.equal(denials,60);
    await owner.bringToFront();
    await owner.goto("/status",{waitUntil:"domcontentloaded"});
    const stats=await owner.request.get(root+"/monitor?workspace_id="+workspace,{maxRetries:2});
    assert.equal(stats.status(),200);
    const usage=await stats.json();
    assert(usage.calls>=5 && usage.tokens>0 && usage.jobs===3 && usage.failures===0);
    assert.equal(usage.plans,1);
    assert(Date.parse(usage.last_sweep)>Date.now()-7200000,"No recent confirmed retention sweep");
    assert(usage.unpriced>0 || Number(usage.estimate_usd)>0);
    console.log("60 cross-role writes and 5 monitor requests denied",usage);
    const history=await pages.privacy.request.get(root+"/quiet?workspace_id="+workspace+"&role=privacy");
    assert.equal(history.status(),200);
    assert.deepEqual((await history.json()).turns.map(t=>t.intent),["task_optout"]);
    await expect(owner.getByText("Workspace activity over the last 24 hours")).toBeVisible({timeout:60000});
    writeFileSync("../reports/monitor.json",JSON.stringify({denials,usage},null,2)+"\n");
  }
  writeFileSync("../reports/commands.json",JSON.stringify(records,null,2)+"\n");
}