// ui_fp_drive.mjs — TODO-006 Vue 端真实双宿主（AutoNotes + AutoTodo）UI 验收驱动。
import fs from "node:fs";
import { pathToFileURL } from "node:url";

const mod = await import(pathToFileURL(process.env.PLAYWRIGHT_MODULE).href);
const chromium = mod.chromium;

const [notesUrl, todoUrl, policyPath] = process.argv.slice(2);
const results = [];
let lastAt = Date.now();
function record(step, ok, detail = "", prepared = false) {
  const now = Date.now();
  const seconds = Math.round(((now - lastAt) / 1000) * 1000) / 1000;
  lastAt = now;
  results.push({ step, ok: !!ok, detail, seconds, prepared });
  console.log((ok ? "PASS" : "FAIL") + ": " + step + (detail ? " — " + detail : ""), );
}

const browser = await chromium.launch({ headless: true });
const errors = [];
try {
  const ctx = await browser.newContext();
  const np = await ctx.newPage();
  np.on("pageerror", (e) => errors.push("notes:" + e.message));
  await np.goto(notesUrl, { waitUntil: "networkidle" });
  await np.getByText("设计评审笔记").first().waitFor({ timeout: 15000 });
  record("vue-notes-loaded", true, "", true);

  await np.getByRole("button", { name: "行动项" }).first().click();
  await np.getByText("行动项面板").first().waitFor({ timeout: 8000 });
  record("vue-panel-opened", true);

  // Create item in panel
  const inp = np.locator('input[placeholder*="添加关联到当前文档的行动项"]').first();
  await inp.fill("Vue笔记新建行动项");
  await np.getByRole("button", { name: "添加行动项" }).first().click();
  await np.getByText("Vue笔记新建行动项").first().waitFor({ timeout: 8000 });

  // Link existing native item
  const linkBtn = np.getByRole("button", { name: "关联" }).first();
  await linkBtn.click();
  await np.getByText("现有原生任务").first().waitFor({ timeout: 8000 });

  // Toggle done
  await np.getByRole("button", { name: "完成" }).first().click();
  await np.getByText("已完成").first().waitFor({ timeout: 8000 });

  // Open AutoTodo hint
  await np.getByRole("button", { name: "打开 AutoTodo" }).first().click();
  await np.getByText("AutoTodo 已就绪").first().waitFor({ timeout: 8000 });
  const bodyTxt = await np.locator("body").innerText();
  const mId = bodyTxt.match(/#(\d+)\s+Vue笔记新建行动项/);
  const createdId = mId ? mId[1] : "";
  record("vue-v02-create-link-done", createdId !== "", "id=#" + createdId);

  // Open AutoTodo workbench in second tab & verify same ID, origin, revisit, and round-trip edit
  const tp = await ctx.newPage();
  tp.on("pageerror", (e) => errors.push("todo:" + e.message));
  await tp.goto(todoUrl, { waitUntil: "networkidle" });
  await tp.getByText("AutoTodo").first().waitFor({ timeout: 15000 });
  await tp.getByText("Vue笔记新建行动项").first().click();
  await tp.getByText("note:n-1").first().waitFor({ timeout: 8000 });
  await tp.getByRole("button", { name: "打开来源" }).first().click();
  await tp.getByText("上下文：note:n-1").first().waitFor({ timeout: 8000 });
  const todoTxt = await tp.locator("body").innerText();
  record("vue-v02-todo-same-id-and-origin", todoTxt.includes("#" + createdId) && todoTxt.includes("已交付"), "id=#" + createdId);

  // V-02 round-trip: edit status in AutoTodo -> read back in AutoNotes panel
  await tp.getByRole("button", { name: "编辑" }).first().click();
  await tp.getByRole("button", { name: "进行中" }).first().click();
  await tp.getByRole("button", { name: "保存" }).first().click();
  await tp.getByText("进行中").first().waitFor({ timeout: 8000 });
  await np.getByRole("button", { name: "关闭" }).first().click();
  await np.getByRole("button", { name: "行动项" }).first().click();
  await np.getByText("行动项面板").first().waitFor({ timeout: 8000 });
  await np.getByText("进行中").first().waitFor({ timeout: 8000 });
  const npTxtAfterEdit = await np.locator("body").innerText();
  record("vue-v02-todo-edit-readback", npTxtAfterEdit.includes("进行中") && npTxtAfterEdit.includes("#" + createdId), "id=#" + createdId);

  // Close panel in AutoNotes and continue editing note body (V-04)
  await np.getByRole("button", { name: "关闭" }).first().click();
  const bodyTa = np.locator('textarea[placeholder="Start writing..."]').first();
  await bodyTa.fill("关闭面板后继续编辑正文");
  await np.getByRole("button", { name: "Save" }).first().click();
  await np.getByText("Saved").first().waitFor({ timeout: 8000 });
  record("vue-v04-notes-editable-after-close", true);

  // V-04: Permission denied keeps draft & retry succeeds after restoring policy
  await np.getByRole("button", { name: "行动项" }).first().click();
  await np.getByText("行动项面板").first().waitFor({ timeout: 8000 });
  const origPolicy = fs.readFileSync(policyPath, "utf-8");
  const pol = JSON.parse(origPolicy);
  pol.entries[0].scopes = [];
  fs.writeFileSync(policyPath, JSON.stringify(pol, null, 2), "utf-8");

  await inp.fill("失败保留草稿重试成功");
  await np.getByRole("button", { name: "添加行动项" }).first().click();
  await np.getByText("permission_denied").first().waitFor({ timeout: 8000 });
  const keptVal = await inp.inputValue();
  record("vue-v04-fail-keeps-draft", keptVal === "失败保留草稿重试成功", "kept=" + keptVal);

  fs.writeFileSync(policyPath, origPolicy, "utf-8");
  await np.getByRole("button", { name: "重试" }).first().click();
  await np.getByText("失败保留草稿重试成功").first().waitFor({ timeout: 8000 });
  record("vue-v04-retry-succeeds", true);
  record("vue-zero-page-errors", errors.length === 0, errors.join("; "));
} finally {
  await browser.close();
}

console.log("SUMMARY " + JSON.stringify({ results }));
process.exit(results.every((r) => r.ok) ? 0 : 1);
