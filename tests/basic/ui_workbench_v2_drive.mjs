// ui_workbench_v2_drive.mjs — TODO-007 Vue 端验证驱动
import { pathToFileURL } from "node:url";

const mod = await import(pathToFileURL(process.env.PLAYWRIGHT_MODULE).href);
const chromium = mod.chromium;

const [frontUrl] = process.argv.slice(2);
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

  // 1. AUTO_TODO_INITIAL_VIEW=board -> board columns visible immediately
  await page.getByText("待开始").first().waitFor({ timeout: 5000 });
  const cols = await page.locator(".board-col").count();
  record("vue-v03-initial-view-board", cols === 4, "cols=" + cols, true);

  // 2. Switch to Tree, check rollup & blocked badge
  await page.getByRole("button", { name: "路线树" }).first().click();
  await page.getByText("1/2 已交付").first().waitFor({ timeout: 5000 });
  await page.getByText("阻塞").first().waitFor({ timeout: 5000 });
  record("vue-v02-rollup-and-blocked", true);

  // 3. Today scope filters out done (Alpha子任务一) and 2099-12-31 (Beta子任务二)
  await page.getByRole("button", { name: "今天" }).first().click();
  await page.waitForTimeout(400);
  const bodyToday = await page.locator("body").innerText();
  const todayOk = bodyToday.includes("Alpha主目标") && !bodyToday.includes("Beta子任务二") && !bodyToday.includes("Alpha子任务一");
  record("vue-v02-today-scope-filter", todayOk);

  // 4. All scope + search + filter preserved across Tree -> Board -> List
  await page.getByRole("button", { name: "全部工作项" }).first().click();
  await page.getByText("Beta子任务二").first().waitFor({ timeout: 5000 });
  const searchBox = page.locator('input[placeholder*="搜索工作项"]').first();
  await searchBox.fill("beta");
  await page.getByRole("button", { name: "阻塞" }).first().click();
  await page.waitForTimeout(200);
  await page.getByText("Beta子任务二").first().click();
  await page.getByRole("button", { name: "看板" }).first().click();
  await page.locator(".board-col").first().waitFor({ timeout: 5000 });
  const boardTexts = await page.locator(".board-col").allInnerTexts();
  const boardAll = boardTexts.join("\n");
  await page.getByRole("button", { name: "清单" }).first().click();
  await page.getByText("下一步").first().waitFor({ timeout: 5000 });
  const listCardCount = await page.getByText("Beta子任务二").count();
  const alpha1Count = await page.getByText("Alpha子任务一").count();
  record("vue-v02-search-filter-cross-view",
         boardAll.includes("Beta子任务二") && !boardAll.includes("Alpha主目标")
         && listCardCount >= 1 && alpha1Count === 0,
         `listBeta=${listCardCount} alpha1=${alpha1Count}`);

  // Clear search & filter
  await searchBox.fill("");
  await page.getByRole("button", { name: "全部" }).first().click();
  await page.getByRole("button", { name: "路线树" }).first().click();

  // 5. Detail edit: notes + P0 + remove link + reload
  await page.getByText("Beta子任务二").first().click();
  await page.getByRole("button", { name: "编辑" }).first().click();
  await page.locator('input[placeholder*="工作项备注"]').first().fill("Vue备注详情");
  await page.getByRole("button", { name: "P0" }).first().click();
  await page.getByRole("button", { name: "保存" }).first().click();
  await page.getByText("Vue备注详情").first().waitFor({ timeout: 5000 });
  await page.getByRole("button", { name: "移除" }).first().click();
  await page.waitForTimeout(300);
  await page.reload({ waitUntil: "networkidle" });
  await page.getByRole("button", { name: "路线树" }).first().click();
  await page.getByText("Beta子任务二").first().click();
  const bodyReload = await page.locator("body").innerText();
  record("vue-v03-edit-details-link-persist",
         bodyReload.includes("Vue备注详情") && bodyReload.includes("P0") && errors.length === 0,
         "errors=" + errors.length);
} finally {
  await browser.close();
}

console.log("SUMMARY " + JSON.stringify({ results }));
if (results.some((r) => !r.ok)) process.exit(1);
