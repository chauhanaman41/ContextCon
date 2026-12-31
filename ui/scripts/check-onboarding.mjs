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
  try { await expect(locator).toBeVisible({timeout: 75000}); }
  catch (error) {
    const page = locator.page();
    console.error("Missing", locator.toString(), "alert", (await page.locator('[role="alert"]').first().textContent({timeout:500}).catch(()=>"none"))?.slice(0,110));
    throw error;
  }
};
async function user(firstName) {
  const emailAddress = "qh" + randomUUID().slice(0,8) + "+clerk_test@example.com";
  const account = await client.users.createUser({emailAddress:[emailAddress], firstName, lastName:"Test", skipPasswordRequirement:true});
  created.push(account.id);
  const page = await browser.newPage({baseURL});
  page.setDefaultTimeout(30000);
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
try {
  await clerkSetup({publishableKey,secretKey});
  const {page} = await user("Owner");
  console.log("Signed in");
  await page.goto("/tool",{waitUntil:"domcontentloaded"});
  await visible(page.locator(".stats"));
  await expect(page.locator(".deskInner h1")).toHaveText("Contact policy");
  await expect(page.locator(".profile b")).toHaveText("Owner");
  await expect(page.locator('input[name="role"]')).toHaveCount(0);
  const areas = page.locator(".railRoleBtn");
  await expect(areas).toHaveCount(5);
  for (const [index, title] of ["Campaign plan","Contact policy","Support holds","Account protection","Consent requests"].entries()) {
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
  await visible(page.getByText("Contact policy saved."));
  await page.reload({waitUntil:"domcontentloaded"});
  await visible(page.locator(".stats"));
  await expect(page.locator(".deskInner h1")).toHaveText("CRM import");
  await page.getByRole("button",{name:/Load sample CSV/}).click();
  await page.getByRole("button",{name:"Import accounts"}).click();
  await page.getByRole("button",{name:"Confirm"}).click();
  await visible(page.getByText("CRM snapshot imported."));
  await page.reload({waitUntil:"domcontentloaded"});
  await visible(page.locator(".stats"));
  await expect(page.locator(".deskInner h1")).toHaveText("Campaign plan");
  await expect(page.locator(".stats b").first()).toHaveText("8");
  console.log("Saved policy, import and campaign resume passed");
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
  await member.goto("/tool?role=privacy");
  await visible(member.locator(".stats"));
  await expect(member.locator(".deskInner h1")).toHaveText("Campaign plan");
  await member.locator(".workspacePicker").selectOption({index:0});
  await visible(member.locator(".stats"));
  await expect(member.locator(".railRoleBtn")).toHaveCount(5);
  await expect(member.locator(".deskInner h1")).toHaveText("Contact policy");
  assert.deepEqual(errors,[]);
  console.log("Invite-first signup, restricted view, forbidden deep link and workspace switch passed");
} catch(e) {
  console.error(e.name, e.errors?.map(err=>[err.code,err.meta?.paramName]) ?? String(e.message).split("\n")[0].slice(0,120));
  process.exitCode=1;
} finally {
  await browser.close();
  for (const id of created) await client.users.deleteUser(id);
  console.log("Temporary Clerk users removed",created.length);
}
