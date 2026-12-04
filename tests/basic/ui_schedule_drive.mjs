// ui_schedule_drive.mjs — TODO-008 Vue 端日程、重复与近期7天验证驱动
import { pathToFileURL } from "node:url";

const mod = await import(pathToFileURL(process.env.PLAYWRIGHT_MODULE).href);
const chromium = mod.chromium;

const [frontUrl, today] = process.argv.slice(2);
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
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(frontUrl, { waitUntil: "networkidle" });
  await page.getByText("AutoTodo").first().waitFor({ timeout: 15000 });
  record("vue-sched-loaded", true, "", true);

  // 1. Create weekly recurring task due today
  await page.getByRole("button", { name: "+ 新建" }).first().click();
  await page.locator('input[placeholder*="输入工作项标题"]').first().fill("每周例会");
  await page.locator('input[placeholder="YYYY-MM-DD"]').first().fill(today);
  await page.getByRole("button", { name: "每周" }).first().click();
  await page.getByRole("button", { name: "创建" }).first().click();
  await page.getByText("每周例会").first().waitFor({ timeout: 5000 });

  // 2. Select 每周例会 (so 远期目标 isn't in detail drawer), then switch to "近期 7 天"
  await page.getByText("每周例会").first().click();
  await page.getByRole("button", { name: "近期 7 天" }).first().click();
  await page.waitForFunction(() => !document.body.innerText.includes("远期目标"), { timeout: 5000 }).catch(() => {});
  const bodyUp = await page.locator("body").innerText();
  record("vue-v03-upcoming-scope",
         bodyUp.includes("每周例会") && !bodyUp.includes("远期目标"),
         `hasWeekly=${bodyUp.includes("每周例会")} hasFar=${bodyUp.includes("远期目标")}`);

  // 3. Mark done via Detail Edit -> auto-spawns +7d occurrence in All scope & persists across reload
  await page.getByRole("button", { name: "全部工作项" }).first().click();
  await page.getByText("每周例会").first().click();
  await page.getByRole("button", { name: "编辑" }).first().click();
  await page.getByRole("button", { name: "已交付" }).last().click();
  await page.getByRole("button", { name: "保存" }).first().click();
  await page.waitForTimeout(400);
  await page.reload({ waitUntil: "networkidle" });
  const countAfter = await page.getByText("每周例会").count();
  record("vue-v03-recurrence-rollover-persist",
         countAfter >= 2 && errors.length === 0,
         `count=${countAfter} errors=${errors.length}`);
} finally {
  await browser.close();
}

console.log("SUMMARY " + JSON.stringify({ results }));
if (results.some((r) => !r.ok)) process.exit(1);
