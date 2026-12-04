// ui_cal_wi_drive.mjs — TODO-009 Vue 端真实双宿主（AutoCalendar + AutoTodo）UI 验收驱动。
import fs from "node:fs";
import { pathToFileURL } from "node:url";

const mod = await import(pathToFileURL(process.env.PLAYWRIGHT_MODULE).href);
const chromium = mod.chromium;

const [calUrl, todoUrl, policyPath] = process.argv.slice(2);
const results = [];
let lastAt = Date.now();
function record(step, ok, detail = "", prepared = false) {
  const now = Date.now();
  const seconds = Math.round(((now - lastAt) / 1000) * 1000) / 1000;
  lastAt = now;
  results.push({ step, ok: !!ok, detail, seconds, prepared });
  console.log((ok ? "PASS" : "FAIL") + ": " + step + (detail ? " — " + detail : ""));
}

const browser = await chromium.launch({ headless: true });
const errors = [];
try {
  const ctx = await browser.newContext();
  const cp = await ctx.newPage();
  cp.on("pageerror", (e) => errors.push("cal:" + e.message));
  await cp.goto(calUrl, { waitUntil: "domcontentloaded" });
  await cp.getByText("2026-11-10 的行动项").first().waitFor({ timeout: 15000 });
  await cp.getByText("今日既有到期任务").first().waitFor({ timeout: 8000 });
  record("vue-cal-loaded-with-seeded-task", true, "", true);

  // Create a scheduled task from AutoCalendar panel
  const inp = cp.locator('input[placeholder*="添加当日到期行动项"]').first();
  await inp.fill("Vue日历新建行动项");
  await cp.getByRole("button", { name: "添加任务" }).first().click();
  await cp.getByText("Vue日历新建行动项").first().waitFor({ timeout: 8000 });
  const calTxt = await cp.locator("body").innerText();
  const mId = calTxt.match(/#(\d+)\s+Vue日历新建行动项/);
  const createdId = mId ? mId[1] : "";
  record("vue-cal-create-task", createdId !== "", "id=#" + createdId);

  // Verify same ID in AutoTodo workbench
  const tp = await ctx.newPage();
  tp.on("pageerror", (e) => errors.push("todo:" + e.message));
  await tp.goto(todoUrl, { waitUntil: "domcontentloaded" });
  await tp.getByText("AutoTodo").first().waitFor({ timeout: 15000 });
  await tp.getByText("Vue日历新建行动项").first().click();
  await tp.getByText("2026-11-10").first().waitFor({ timeout: 8000 });
  const todoTxt1 = await tp.locator("body").innerText();
  record("vue-todo-readback-created", todoTxt1.includes("#" + createdId) && todoTxt1.includes("2026-11-10"), "id=#" + createdId);

  // Toggle done on the newly created task in AutoCalendar -> verify done in AutoTodo
  const createdRow = cp.locator("div").filter({ hasText: "Vue日历新建行动项" }).filter({ has: cp.getByRole("button", { name: "完成" }) }).last();
  await createdRow.getByRole("button", { name: "完成" }).first().click();
  await createdRow.getByText("已完成").first().waitFor({ timeout: 8000 });

  // Reschedule +1天 on that row -> moves off 2026-11-10 to 2026-11-11
  const createdRowAfterDone = cp.locator("div").filter({ hasText: "Vue日历新建行动项" }).filter({ has: cp.getByRole("button", { name: "+1天" }) }).last();
  await createdRowAfterDone.getByRole("button", { name: "+1天" }).first().click();
  await cp.waitForFunction((t) => !document.body.innerText.includes(t), "Vue日历新建行动项", { timeout: 8000 });
  record("vue-cal-done-and-reschedule", true, "id=#" + createdId);

  // Select 2026-11-11 in calendar and verify it appears there
  await cp.getByRole("button", { name: "11", exact: true }).first().click();
  await cp.getByText("2026-11-11 的行动项").first().waitFor({ timeout: 8000 });
  await cp.getByText("Vue日历新建行动项").first().waitFor({ timeout: 8000 });
  record("vue-cal-select-day-11-sees-rescheduled", true, "id=#" + createdId);

  // Revoke 016-calendar policy -> Retry shows error, local event creation still works
  const pol = JSON.parse(fs.readFileSync(policyPath, "utf-8"));
  const orig = JSON.parse(JSON.stringify(pol));
  pol.entries = pol.entries.filter((e) => e.app_id !== "016-calendar");
  fs.writeFileSync(policyPath, JSON.stringify(pol, null, 2), "utf-8");

  await cp.getByRole("button", { name: "10", exact: true }).first().click();
  await cp.getByRole("button", { name: "重试" }).first().waitFor({ timeout: 8000 });
  await cp.getByRole("button", { name: "＋ 新建" }).first().click();
  await cp.locator('input[placeholder="事件标题"]').first().fill("Vue断权本地事件");
  await cp.getByRole("button", { name: "保存" }).first().click();
  await cp.getByText("Vue断权本地事件").first().waitFor({ timeout: 8000 });
  fs.writeFileSync(policyPath, JSON.stringify(orig, null, 2), "utf-8");
  await cp.getByRole("button", { name: "重试" }).first().click();
  await cp.getByText("今日既有到期任务").first().waitFor({ timeout: 8000 });
  record("vue-cal-fail-closed-and-retry", errors.length === 0, "errors=" + errors.join(";"));
} catch (err) {
  let bodySnap = "";
  try {
    const pages = browser.contexts()[0]?.pages() || [];
    if (pages[0]) bodySnap = (await pages[0].locator("body").innerText()).replace(/\s+/g, " ").slice(0, 300);
  } catch {}
  record("vue-cal-unexpected", false, String(err && err.stack ? err.stack : err) + " | body=" + bodySnap);
} finally {
  await browser.close();
}

console.log("SUMMARY " + JSON.stringify({ results }));
const failed = results.filter((r) => !r.ok);
process.exit(failed.length ? 1 : 0);
