// Run against local Next + FastAPI or the verified hosted project and a development Clerk instance only.
import { authorize } from "./mcp-oauth.mjs";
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
  try { await expect(locator).toBeVisible({timeout: 75000}); }
  catch (error) {
    const page = locator.page();
    console.error("Missing", locator.toString(), "alert", (await page.locator('[role="alert"]').first().textContent({timeout:500}).catch(()=>"none"))?.slice(0,110), String(error.message).slice(0,220));
    throw error;
  }
};
async function verifyStream(page) {
  const times=await page.evaluate(()=>{
    const start=performance.getEntriesByName("quiet-start")[0].startTime;
    const ms=key=>performance.getEntriesByName("quiet-"+key).map(item=>Math.round(item.startTime-start));
    return {facts:ms("facts")[0],first:ms("delta")[0],chunks:ms("delta").length,done:ms("done")[0]};
  });
  console.log("Quiet AI browser timings (ms)",times);
  assert(times.chunks>0 && times.first<times.done,"Model text must arrive before the saved response");
}
async function remoteChecks(page, member=false) {
  if (!process.argv.includes("--mcp")) return;
  assert(process.argv.includes("--hosted"));
  const url = "https://quiet-hours-api.onrender.com/mcp";
  const workspace = await page.locator(".workspacePicker").evaluateAll(items=>items[0]?.value);
  const popup=await page.context().newPage();
  await setupClerkTestingToken({page:popup});
  let clock=Date.now();
  const send=await authorize(async url=>{
    await popup.goto(url,{waitUntil:"domcontentloaded",timeout:90000});
    let login=false;
    for(let i=0;i<60;i++){
      if(!login && new URL(popup.url()).hostname==="on-sponge-1392.accounts.dev" && await popup.locator("input[name=identifier]").isVisible()){
        login=true;
        const emailAddress=await page.evaluate(()=>window.Clerk.user.primaryEmailAddress.emailAddress);
        await clerk.signIn({page:popup,emailAddress});
        console.log("Signed into consent portal");
        await popup.goto(url,{waitUntil:"domcontentloaded",timeout:90000});
      }
      if(popup.url().startsWith("http://127.0.0.1:43871/"))return;
      const allow=popup.getByRole("button",{name:/^Allow( access)?$|^Authorize$|^Accept$/i}).first();
      if(new URL(popup.url()).hostname==="on-sponge-1392.accounts.dev" && await allow.isVisible()) {await allow.click();return;}
      await popup.waitForTimeout(600);
    }
    throw Error("Consent screen unavailable");
  },{now:()=>clock});
  await popup.close();
  async function rpc(method,params) {
    const {result}=await send({jsonrpc:"2.0",id:1,method,params},workspace);
    assert(result,method);
    return result;
  }
  await rpc("initialize",{protocolVersion:"2025-06-18",capabilities:{},clientInfo:{name:"quiet-check",version:"1"}});
  clock+=86400000*365;
  assert.equal((await rpc("tools/list",{})).tools.length,7);
  console.log("MCP OAuth and automatic refresh passed");
  if(process.argv.includes("--matrix"))await (await import("./command-matrix.mjs")).matrix(page,user,baseURL);
  else if(process.argv.includes("--oauth-only"))return;
  const call=(name,args={})=>rpc("tools/call",{name,arguments:args});
  if(member) {
    const denied=await call("audience",{role:"privacy"});
    assert(denied.isError && denied.content[0].text.includes("403"));
    console.log("MCP member scope denial passed");
    return;
  }
  assert.equal((await fetch(url,{method:"POST"})).status,401);

  assert(!(await call("workspace_status")).isError);
  const context=await call("customer_context",{role:"support",account:"AC103"});
  assert(!context.isError,context.content[0].text.slice(0,120));
  const {profile}=JSON.parse(context.content[0].text);
  assert.equal(profile.account,"AC103");
  assert(!("owner" in profile || "consent" in profile));
  console.log("Public MCP session, discovery and support projection passed");
  async function tool(name,args) {
    const result=await call(name,args);
    assert(!result.isError,name+" failed: "+result.content[0].text.slice(0,110));
    return JSON.parse(result.content[0].text);
  }
  const list=await tool("audience",{role:"lifecycle"});
  assert.equal(list.total,8);
  const guidance=await tool("ask_quiet",{role:"lifecycle",question:"Explain this account",account:"AC103",request_id:randomUUID()});
  assert(guidance.answer.includes("Support hold"),"Expected support hold, intent "+guidance.intent);
  console.log("MCP assistant grounding passed");
  const job=await tool("start_campaign_job",{action:"plan",revision:list.revision,request_id:randomUUID()});
  let state=job;
  const deadline=Date.now()+900000;
  while(["queued","running"].includes(state.status)){
    assert(Date.now()<deadline,"MCP job timeout");
    await new Promise(resolve=>setTimeout(resolve,6000));
    state=await tool("job_status",{job_id:job.job_id});
  }
  assert.equal(state.status,"completed",state.error);
  const review=await tool("campaign_review",{});
  assert(review.trace.length>0,"Missing MCP draft trace");
  assert.equal(review.revision,list.revision+1,"Unexpected MCP draft revision");
  console.log("MCP audience, Quiet AI, campaign job, polling and review passed");
}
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
async function campaign(page) {
  await page.goto("/tool",{waitUntil:"domcontentloaded"});
  await visible(page.locator(".stats"));
  let revision=0;
  async function command(role,action,extra={}) {
    const job=["plan","results","accept"].includes(action);
    const payload={role,action,revision,...extra};
    const response=await page.request.post("/api/proxy/workspace"+(job?"/jobs":""),{
      headers:{Origin:baseURL,"Idempotency-Key":randomUUID()},data:payload,timeout:60000
    });
    assert.equal(response.status(),job?202:200,action+" "+response.status());
    let data=await response.json();
    if(job){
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
  const csv=(await (await page.request.get("/sample/contacts")).text()).trim()+"\n"+
    Array.from({length:80},(_,i)=>"QA"+i+",activation,email,0,yes,none,direct").join("\n");
  await command("operations","policy",{policy:{cap:2,channels:["email","in_app_badge"],passage:"Never invent discounts or SLA numbers."}});
  await command("operations","import",{csv});
  for(const [role,action,account] of [["support","hold","AC101"],["support","resolve","AC101"],["sales","protect","AC102"],["sales","release","AC102"],["privacy","optout","AC107"],["privacy","delete","AC108"]])
    await command(role,action,{account});
  const first=await command("lifecycle","plan");
  assert.equal(Object.keys(first.plan).length,83);
  await command("lifecycle","approve");
  const {plan}=await command("lifecycle","export");
  const results="account,converted\n"+Object.entries(plan).map(([k,p])=>k+","+(p.variant===0?"yes":"no")).join("\n");
  await command("lifecycle","results",{csv:results});
  await command("lifecycle","accept",{stage:"activation"});
  await command("operations","import",{csv:csv.split("\n").filter(l=>!l.startsWith("AC108,")).join("\n")});
  const second=await command("lifecycle","plan");
  assert.equal(Object.keys(second.plan).length,83);
  assert.equal(Object.values(second.plan).filter(p=>p.stage==="activation"&&p.variant===0).length,81);
  assert(second.trace.some(t=>t.lesson));
  console.log("Both cycles and lesson retrieval passed");
}

try {
  await clerkSetup({publishableKey,secretKey});
  const {page} = await user("Owner");
  console.log("Signed in");
  if(process.argv.includes("--matrix"))await (await import("./command-matrix.mjs")).matrix(page,user,baseURL);
  else if(process.argv.includes("--oauth-only"))await remoteChecks(page);
  else if(process.argv.includes("--cycles")) await campaign(page);
  else {
  await page.goto("/tool",{waitUntil:"domcontentloaded"});
  await visible(page.locator(".stats"));
  await expect(page.locator(".deskInner h1")).toHaveText("Contact policy");
  await expect(page.locator(".profile b")).toHaveText("Owner");
  await expect(page.locator('input[name="role"]')).toHaveCount(0);
  const design=process.argv.includes("--design");
  const capture=async name=>{
    if(design)await page.screenshot({path:"../.pytest_cache/"+name+".png"});
  };
  await capture("policy");
  const areas = page.locator(".railRoleBtn");
  await expect(areas).toHaveCount(5);
  if (!process.argv.includes("--tools-only")) for (const [index, title] of ["Campaign plan","Contact policy","Support holds","Account protection","Consent requests"].entries()) {
    await areas.nth(index).click();
    await expect(page.locator(".deskInner h1")).toHaveText(title);
    await visible(page.locator(".stats"));
    for (const width of [1280,390]) {
      await page.setViewportSize({width,height:860});
      for (const tab of (await page.locator(".rail nav button").all()).slice(0,-1)) {
        await tab.click();
        await expect(page.locator(".deskInner h1")).toHaveText(await tab.innerText());
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),title+" "+width);
      }
    }
    console.log(title,"passed");
  }
  await areas.nth(1).click();
  await visible(page.locator(".stats"));
  await page.getByText("Use sample passage").click();
  await page.getByRole("button",{name:"Save policy"}).click();
  await page.getByRole("button",{name:"Confirm"}).click();
  await visible(page.locator(".notice").getByText("Contact policy saved."));
  await page.reload({waitUntil:"domcontentloaded"});
  await visible(page.locator(".stats"));
  await expect(page.locator(".deskInner h1")).toHaveText("CRM import");
  await page.getByRole("button",{name:/Load sample CSV/}).click();
  await page.getByRole("button",{name:"Import accounts"}).click();
  await page.getByRole("button",{name:"Confirm"}).click();
  await visible(page.locator(".notice").getByText("CRM snapshot imported."));
  await page.reload({waitUntil:"domcontentloaded"});
  await visible(page.locator(".stats"));
  await expect(page.locator(".deskInner h1")).toHaveText("Campaign plan");
  await expect(page.locator(".stats b").first()).toHaveText("8");
  console.log("Saved policy, import and campaign resume passed");
  if(process.argv.includes("--tasks")){
    await areas.nth(2).click();
    await expect(page.locator(".deskInner h1")).toHaveText("Support holds");
    await page.getByRole("button",{name:"Open Quiet AI"}).click();
    await page.getByLabel("Account context").selectOption("AC101");
    const ask=async q=>page.getByRole("button",{name:q,exact:true}).click();
    for(const task of ["Place a support hold","Resolve this hold"]){
      await ask(task);
      const review=page.locator(".qaTask .pill");
      await visible(review);
      await review.click();
      await expect(review).toContainText("Confirm");
      const posted=page.waitForResponse(r=>r.url().includes("/workspace")&&r.request().method()==="POST"&&!r.url().includes("/workspace/quiet"));
      await review.click();
      const reply=await posted;
      assert.equal(reply.status(),200);
      assert.equal((await reply.json()).rows.find(r=>r.account==="AC101").ticket,task.startsWith("Place")?"P1":"resolved");
      await expect(review).toHaveCount(0);
    }
    await ask("List urgent tickets");
    const helpful=page.getByRole("button",{name:"Helpful",exact:true}).last();
    await visible(helpful);
    await helpful.click();
    await expect(helpful).toHaveAttribute("aria-pressed","true",{timeout:30000});
    await ask("List urgent tickets");
    await visible(page.getByText("Used your feedback and checked the current source."));
    await page.getByLabel("Ask Quiet AI").fill("Of those, list P1 tickets");
    await page.getByLabel("Send question").click();
    await expect(page.locator(".qaBox article")).toHaveCount(5,{timeout:90000});
    await expect(page.locator(".qaBox article").last()).toContainText("1 of 8 accounts match (P1, urgent)");
    await expect(page.locator(".qaBox article").last()).toContainText("AC103");
    await page.getByLabel("Close Quiet AI").click();
    await areas.nth(0).click();
    await expect(page.locator(".deskInner h1")).toHaveText("Campaign plan");
    console.log("Confirmed chat writes and verified feedback passed");
  }
  if (!process.argv.includes("--tools-only")) {
  if (process.argv.includes("--quiet")) {
    await page.getByRole("button",{name:"Open Quiet AI"}).click();
    await page.getByLabel("Account context").selectOption("AC103");
    if(process.argv.includes("--cancel")){
      for(const [phase,expected] of [["Reading shared context","prevented"],["Writing a reply","interrupted"]]){
        await page.getByRole("button",{name:"Explain this account",exact:true}).click();

        const cancel=page.waitForResponse(r=>r.url().includes("/workspace/quiet/cancel"));
        // Respond on the first rendered frame, without Playwright assertion backoff.
        await page.waitForFunction(phase=>{
          const stop=document.querySelector('button[aria-label="Stop generating"]');
          if(!stop || !document.querySelector(".qaThinking")?.textContent?.includes(phase))return false;
          stop.click();
          return true;
        },phase,{timeout:60000});
        const response=await cancel;
        assert.equal(response.status(),200);
        const {status}=await response.json();
        console.log("Stop result",phase,status);
        assert.equal(status,expected);
        await expect(page.locator(".qaThinking")).toHaveCount(0);
        await expect(page.locator(".qaBox article")).toHaveCount(0);
        const history=await page.request.get("/api/proxy/workspace/quiet?role=lifecycle");
        assert.equal(history.status(),200);
        assert.equal((await history.json()).turns.length,0);
      }
    }
    await page.getByRole("button",{name:"Explain this account",exact:true}).click();
    await expect(page.locator(".qaBox article p, .qaBox [role=alert]").last()).toBeVisible({timeout:240000});
    await expect(page.locator(".qaBox article p, .qaBox [role=alert]").last()).toContainText("Support hold");
    await verifyStream(page);
    if(design){
      await expect(page.locator(".qaData").last()).toBeVisible();
      await capture("mobile-chat");
      await page.getByLabel("Ask Quiet AI").fill("What happened previously? Show the history.");
      await page.getByLabel("Send question").click();
      await expect(page.locator(".qaBox article")).toHaveCount(2,{timeout:180000});
      await expect(page.locator(".qaBox article").last()).toContainText("activity");
      await verifyStream(page);
      assert(await page.locator(".qaBox").evaluate(el=>el.scrollWidth<=el.clientWidth));
      await page.setViewportSize({width:1280,height:860});
    }
    await page.getByLabel("Toggle full page").click();
    await expect(page.locator(".qaWide")).toBeVisible();
    await capture("full-chat");
    await page.getByLabel("Close Quiet AI").click();
    console.log("Quiet AI account grounding passed");
  }
  await page.getByText("Team & invites",{exact:true}).first().click();
  await visible(page.locator("#invite-email"));
  console.log("Inviting");
  const guest = await user("Member");
  await page.locator("#invite-email").fill(guest.emailAddress);
  await page.getByText("Create one-time invite link").click();
  const link = page.locator(".inviteLinkBox code");
  await visible(link);
  const invite = await link.innerText();
  assert(invite.startsWith(baseURL+"/invite/"));
  const member = guest.page;
  await member.goto(invite);
  await member.getByRole("button",{name:"Accept invitation"}).click();
  await visible(member.getByText("You joined the workspace"));
  await member.getByRole("button",{name:"Open workspace"}).click();
  await visible(member.locator(".stats"));
  await expect(member.locator(".deskInner h1")).toHaveText("Campaign plan");
  await expect(member.locator(".railRoleBtn, .teamPanel")).toHaveCount(0);
  await expect(member.getByText("Open policy & imports")).toHaveCount(0);
  await remoteChecks(member,true);
  await member.goto("/tool?role=privacy");
  await visible(member.locator(".stats"));
  await expect(member.locator(".deskInner h1")).toHaveText("Campaign plan");
  await member.locator(".workspacePicker").selectOption({index:0});
  await visible(member.locator(".stats"));
  await expect(member.locator(".railRoleBtn")).toHaveCount(5);
  await expect(member.locator(".deskInner h1")).toHaveText("Contact policy");
  }
  await remoteChecks(page);
  assert.deepEqual(errors,[]);
  console.log("Hosted workspace checks passed");
  }
} catch(e) {
  if(process.argv.includes("--design"))console.log(e.stack?.split("\n").filter(l=>l.includes("command-matrix.mjs:")||l.includes("check-onboarding.mjs:")||l.includes("intercepts pointer")).slice(-3));
  console.error(e.name, e.errors?.map(err=>[err.code,err.meta?.paramName]) ?? String(e.message).split("\n")[0].slice(0,120));
  process.exitCode=1;
} finally {
  await browser.close();
  for (const id of created) await client.users.deleteUser(id);
  console.log("Temporary Clerk users removed",created.length);
}
