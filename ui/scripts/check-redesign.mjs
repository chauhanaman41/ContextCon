// Comprehensive Playwright UX regression across all redesigned Quiet Hours routes.
// Usage: node scripts/check-redesign.mjs [--hosted]
import assert from "node:assert/strict";
import { chromium, expect } from "@playwright/test";

const baseURL = process.argv.includes("--hosted")
  ? "https://quiet-hours-self.vercel.app"
  : "http://localhost:3000";

const browser = await chromium.launch({ channel: "chrome", headless: true });
const pageErrors = [];
const failedAssets = [];

try {
  const page = await browser.newPage({ baseURL, viewport: { width: 1280, height: 860 } });
  page.setDefaultTimeout(20000);
  page.on("pageerror", (e) => pageErrors.push(String(e)));
  page.on("response", (r) => {
    // /api/proxy/health is an operator-only endpoint; Vercel intentionally omits QH_OPERATOR_TOKEN.
    const isOperatorHealthUnconfigured =
      r.status() === 503 && r.url().includes("/api/proxy/health");
    if (r.status() >= 500 && !isOperatorHealthUnconfigured) failedAssets.push(`${r.status()} ${r.url()}`);
  });

  // 1. Check all public routes at 1280px and 390px for zero overflow & valid headings.
  const routes = [
    ["/", "Know when"],
    ["/practice", "Try Quiet Hours"],
    ["/evidence", "Campaign evidence."],
    ["/docs", "Field guide"],
    ["/status", "Service status."],
    ["/privacy", "Privacy & accessibility."],
    ["/map", "Every section of Quiet Hours."],
    ["/lab", "Experiment lab"],
  ];

  for (const [route, expectedHeading] of routes) {
    for (const width of [1280, 390]) {
      await page.setViewportSize({ width, height: 860 });
      await page.goto(route, { waitUntil: "domcontentloaded" });
      await expect(page.locator("body")).toContainText(expectedHeading);
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth
      );
      assert(overflow <= 2, `Horizontal overflow on ${route} @ ${width}px: +${overflow}px`);
    }
    console.log(`route ok: ${route} (1280 & 390)`);
  }

  // 2. Friendly 404 page
  await page.setViewportSize({ width: 1280, height: 860 });
  const r404 = await page.goto("/this-page-does-not-exist", { waitUntil: "domcontentloaded" });
  assert.equal(r404.status(), 404);
  await expect(page.locator("body")).toContainText("couldn’t find that page");
  console.log("404 ok");

  // 3. Home: carousel, guided walkthrough, global search, dark theme & language switch
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Next example" }).click();
  await expect(page.locator(".preview")).toContainText("Example 2 of 3");

  await page.getByRole("button",{name:"Show another contact decision"}).click();
  await expect(page.locator(".preview")).toContainText("Example 3 of 3");
  for (const width of [1051, 1150, 1280, 1366]) {
    await page.setViewportSize({width,height:860});
    assert(await page.evaluate(()=>{
      const bounds = s => document.querySelector(s).getBoundingClientRect();
      return bounds(".mast .wordmark").right+10 <= bounds(".mast nav").left &&
        bounds(".mast nav").right+10 <= bounds(".navActions").left &&
        bounds(".navActions").right <= innerWidth && !bounds(".mast .toggle").width;
    }),"Crowded header at "+width);
  }

  // Walkthrough modal + Skip
  await page.getByRole("button", { name: /Start guided tour/i }).click();
  await expect(page.getByRole("dialog", { name: "Guided welcome walkthrough" })).toBeVisible();
  await page.getByRole("button", { name: "Skip" }).click();
  await expect(page.getByRole("dialog", { name: "Guided welcome walkthrough" })).toHaveCount(0);

  // Global search (Ctrl+K)
  await page.keyboard.press("Control+k");
  const palette = page.getByRole("dialog", { name: "Global search" });
  await expect(palette).toBeVisible();
  await palette.getByRole("searchbox").fill("glossary");
  await expect(palette).toContainText("Glossary");
  await page.keyboard.press("Escape");
  await expect(palette).toHaveCount(0);

  // Settings drawer: dark theme + language switch + reset
  await page.getByRole("button", { name: "Open settings" }).click();
  const settings = page.getByRole("dialog", { name: "Workspace settings and preferences" });
  await expect(settings).toBeVisible();
  await settings.getByLabel("Colour theme").selectOption("dark");
  assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), "dark");
  await settings.getByLabel("Interface language").selectOption("hi");
  assert.equal(await page.evaluate(() => document.documentElement.lang), "hi");
  await settings.getByRole("button", { name: "Reset to default layout" }).click();
  assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), "light");
  assert.equal(await page.evaluate(() => document.documentElement.lang), "en");
  await page.keyboard.press("Escape");

  // Help drawer: glossary & support ticket creation
  await page.getByRole("button", { name: "Open help and glossary" }).click();
  const help = page.getByRole("dialog", { name: "Help and learning centre" });
  await expect(help).toBeVisible();
  await help.getByRole("tab", { name: "Glossary" }).click();
  await expect(help).toContainText("Wilson interval");
  await help.getByRole("tab", { name: "Support & feedback" }).click();
  await help.locator("#sup-subject").fill("Test UX check");
  await help.locator("#sup-msg").fill("Verifying local support request reference creation.");
  await help.getByRole("button", { name: "Save request & create reference" }).click();
  await expect(help).toContainText("Your saved requests (1)");
  await page.keyboard.press("Escape");

  // Notifications drawer
  await page.getByRole("button", { name: /Notifications/ }).click();
  const notifs = page.getByRole("dialog", { name: "Notification centre" });
  await expect(notifs).toBeVisible();
  await notifs.getByRole("button", { name: "Send test notice" }).click();
  await expect(notifs).toContainText("Test notification");
  await page.keyboard.press("Escape");
  console.log("global shell ok (carousel, tour, Ctrl+K, settings, theme, i18n, help, support, notifications)");

  // 4. Practice Mode: full interactive flow (add, validate, review, save, undo/redo, chart/table, import dry-run, recycle bin)
  await page.goto("/practice", { waitUntil: "domcontentloaded" });
  await expect(page.locator("body")).toContainText("Practice mode — saves nothing real");
  await expect(page.locator("body")).toContainText("AC-00101");

  // Add account -> inline review -> confirm & save
  await page.getByRole("button", { name: /Add account/i }).click();
  const form = page.getByRole("dialog");
  await form.locator("input").first().fill("AC-00999");
  await form.getByRole("button", { name: "Review entry" }).click();
  await expect(form).toContainText("Review before saving");
  await form.getByRole("button", { name: "Confirm & save" }).click();
  await expect(page.locator("body")).toContainText("AC-00999");

  // Undo & Redo (toolbar button — verify table itself updates)
  await page.locator("header").getByRole("button", { name: "Undo", exact: true }).click();
  await expect(page.locator("table")).not.toContainText("AC-00999");
  await page.locator("header").getByRole("button", { name: "Redo", exact: true }).click();
  await expect(page.locator("table")).toContainText("AC-00999");

  // Card view & row drawer -> Recycle bin -> Restore
  await page.getByRole("button", { name: "Card view" }).click();
  await page.getByText("AC-00999").first().click();
  const detail = page.getByRole("dialog", { name: "Details for AC-00999" });
  await expect(detail).toBeVisible();
  await detail.getByRole("button", { name: "Delete" }).click();
  await page.getByRole("button", { name: "Move to Recycle bin" }).click();
  await page.getByRole("tab", { name: /Recycle bin/ }).click();
  await expect(page.locator("body")).toContainText("AC-00999");
  await page.getByRole("button", { name: "Restore" }).first().click();

  // Dashboard chart <-> table toggle
  await page.getByRole("tab", { name: "Dashboard & charts" }).click();
  await expect(page.getByRole("img", { name: /eligibility/i })).toBeVisible();
  await page.getByRole("button", { name: "Table view" }).click();
  await expect(page.locator("table")).toBeVisible();

  // Import wizard dry-run
  await page.getByRole("tab", { name: "Import wizard" }).click();
  await page.getByRole("button", { name: "Load sample CSV" }).click();
  await page.getByRole("button", { name: /Test run/ }).click();
  await expect(page.locator("body")).toContainText("Preview summary:");
  console.log("practice mode ok (CRUD, undo/redo, card view, drawer, trash/restore, chart/table, import dry-run)");

  // 5. Evidence chart <-> table toggle
  await page.goto("/evidence", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("img", { name: /segment/i })).toBeVisible();
  await page.getByRole("button", { name: "Table view" }).click();
  await expect(page.locator("table")).toBeVisible();
  console.log("evidence ok");

  if (process.argv.includes("--hosted")) {
    for (const route of ["/tool", "/invite/synthetic-check"]) {
      await page.goto(route,{waitUntil:"domcontentloaded"});
      await expect(page.getByText("Welcome back",{exact:true})).toBeVisible();
      const target=new URL(page.url());
      assert.equal(target.origin,baseURL);
      assert.equal(target.pathname,"/sign-in");
      assert.equal(new URL(target.searchParams.get("redirect_url"),baseURL).pathname,route);
      await expect(page.locator(".cl-signIn-root input").first()).toBeVisible();
    }
    console.log("Hosted sign-in and invite return paths passed");
  }

  assert.deepEqual(pageErrors, [], `Page errors: ${pageErrors.join("; ")}`);
  assert.deepEqual(failedAssets, [], `5xx responses: ${failedAssets.join("; ")}`);
  console.log(`ALL REDESIGN CHECKS PASSED (${baseURL})`);
} finally {
  await browser.close();
}
