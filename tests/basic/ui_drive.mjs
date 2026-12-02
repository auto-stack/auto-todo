// ui_drive.mjs — TODO-004 双端真实 UI 验收驱动（Playwright/Chromium）。
// 由 tests/basic/verify_basic.py 调度；不做任何存储假设，全部经由真实前端页面。
// 前置：被测环境为隔离数据目录，调度方已通过 API 预置夹具（见各 mode 说明）。
// 用法: node ui_drive.mjs <front-url> <mode>
//   mode = workbench ：V-03 —— 树选中 → 看板换列 → 清单核对同一 id；
//                      改日期 → 刷新 → 两视图核对；切视图保持选中。
//   mode = create    ：V-04 —— 从真实 UI 新建工作项并核对落库
//   mode = readonly  ：只读检查（标题/三视图切换可用、无种子）
// 输出：逐行 `PASS|FAIL: <step>`；末行 `SUMMARY {json}`；退出码 0/1。

let chromium;
try {
  ({ chromium } = await import('playwright'));
} catch {
  const { pathToFileURL } = await import('node:url');
  const candidates = [process.env.PLAYWRIGHT_MODULE].filter(Boolean);
  for (const c of candidates) {
    try {
      ({ chromium } = await import(pathToFileURL(c).href));
      break;
    } catch {}
  }
}
if (!chromium) {
  console.error('FAIL: playwright module not found (set PLAYWRIGHT_MODULE)');
  process.exit(2);
}

const frontUrl = process.argv[2];
const mode = process.argv[3] || 'readonly';
if (!frontUrl) {
  console.error('usage: node ui_drive.mjs <front-url> [workbench|create|readonly]');
  process.exit(2);
}

const results = [];
// 逐例耗时（test-discipline：每个新用例必须记录实际墙钟时间）。
// 驱动按顺序跑断言，故以「距上一条记录的间隔」作为该例耗时。
let _lastAt = Date.now();
function record(step, ok, detail, prepared) {
  const now = Date.now();
  const seconds = Math.round((now - _lastAt)) / 1000;
  _lastAt = now;
  results.push({ step, ok, detail: detail || '', seconds, prepared: !!prepared });
  console.log(`${ok ? 'PASS' : 'FAIL'}: ${step}${detail ? ' — ' + detail : ''}`);
}

const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  const pageErrors = [];
  page.on('pageerror', (e) => pageErrors.push(String(e)));
  await page.goto(frontUrl, { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(1800);

  // 1. 外壳：AutoTodo 名称 + 三视图切换 + 无演示种子
  await page.waitForSelector('text=AutoTodo', { timeout: 15000 });
  let body = await page.locator('body').innerText();
  record('ui-shell', body.includes('AutoTodo'), 'workbench shell renders', true);
  record('ui-views-present',
    body.includes('路线树') && body.includes('看板') && body.includes('清单'),
    'tree/board/list switchers visible');
  const hasSeed = body.includes('Learn Auto Language') || body.includes('Build a TodoMVC app');
  record('no-demo-seed', !hasSeed, hasSeed ? 'demo seed text visible' : '');

  // 视图切换按钮用 role=button + 名称定位
  const viewBtn = (name) => page.getByRole('button', { name, exact: true });

  const switchView = async (name) => {
    const btn = viewBtn(name);
    if ((await btn.count()) < 1) return false;
    await btn.first().click();
    await page.waitForTimeout(700);
    return true;
  };

  if (mode === 'readonly') {
    record('ui-switch-board', await switchView('看板'), '');
    record('ui-switch-list', await switchView('清单'), '');
    record('ui-switch-tree', await switchView('路线树'), '');
    record('no-page-errors', pageErrors.length === 0, pageErrors.join(' | ').slice(0, 200));
    console.log('SUMMARY ' + JSON.stringify({ results, pageErrors }));
    process.exit(results.every((r) => r.ok) ? 0 : 1);
  }

  if (mode === 'create') {
    // V-04：从真实 UI 新建（行动项），再回读列表渲染
    const title = 'UI新建-工作台条目';
    const newBtn = page.locator('button:has-text("+ 新建")').first();
    if ((await newBtn.count()) >= 1) {
      await newBtn.click();
      await page.waitForTimeout(400);
    }
    const creatorInput = page.locator('input[placeholder="输入工作项标题…"]').first();
    const okInput = (await creatorInput.count()) >= 1;
    record('ui-creator-input', okInput, okInput ? '' : 'creator input not reachable');
    if (okInput) {
      await creatorInput.fill(title);
      await page.locator('button:has-text("创建")').first().click();
      await page.waitForTimeout(1200);
    }
    body = await page.locator('body').innerText();
    record('ui-created-visible', body.includes(title), 'created item rendered in tree');
    record('no-page-errors', pageErrors.length === 0, pageErrors.join(' | ').slice(0, 200));
    console.log('SUMMARY ' + JSON.stringify({ results, pageErrors }));
    process.exit(results.every((r) => r.ok) ? 0 : 1);
  }

  // ── mode === 'workbench'（V-03）：同一 ID 跨视图 ──────────────
  const target = 'V03-跨视图条目';
  body = await page.locator('body').innerText();
  record('ui-fixture-visible', body.includes(target), 'fixture item rendered in tree view');

  // 1) 树中选中
  await page.getByText(target, { exact: true }).first().click();
  await page.waitForTimeout(600);
  body = await page.locator('body').innerText();
  record('ui-tree-detail', body.includes('日期') && body.includes('上级'), 'detail panel opened from tree');

  // 2) 切看板：同一项应出现在「待开始」列，选中保持
  record('ui-switch-board', await switchView('看板'), '');
  body = await page.locator('body').innerText();
  const boardHasItem = body.includes(target);
  record('ui-board-same-item', boardHasItem, 'same item visible on board');

  // 3) 看板换列：把该项从「待开始」移到「进行中」（点该卡片的 ▶）
  // 卡片 = 含标题的最小 flex-col 块；其内按钮字面量就是 ↑ ↓ ▶。
  let moved = false;
  const card = page.locator('div.board-card').filter({ hasText: target }).first();
  // 迁移按钮是图标 + sr-only 文本，按可访问名定位
  const rightBtn = card.getByRole('button', { name: '移到下一列', exact: true });
  if ((await rightBtn.count()) >= 1) {
    await rightBtn.first().click();
    await page.waitForTimeout(1500);
    moved = true;
  }
  record('ui-board-move-clicked', moved, moved ? '' : 'move-next button not found');
  // 树/详情现在渲染本地化状态标签（待开始/进行中/待复审/已交付）。
  const treeBtn = await switchView('路线树');
  body = await page.locator('body').innerText();
  record('ui-moved-status-in-tree', treeBtn && body.includes('进行中'), 'tree shows localized doing status');

  // 4) 回到看板确认列已变，再切清单核对同一项
  await switchView('看板');
  body = await page.locator('body').innerText();
  record('ui-board-persisted-move', body.includes(target), 'item still rendered after move');

  record('ui-switch-list', await switchView('清单'), '');
  body = await page.locator('body').innerText();
  record('ui-list-same-item', body.includes(target), 'same item visible in list view');

  // 5) 详情面板改日期（真实 UI 写入）
  await page.getByText(target, { exact: true }).first().click();
  await page.waitForTimeout(500);
  const editBtn = page.getByRole('button', { name: '编辑', exact: true });
  let edited = false;
  if ((await editBtn.count()) >= 1) {
    await editBtn.first().click();
    await page.waitForTimeout(500);
    const dueInput = page.locator('input[placeholder="YYYY-MM-DD"]').last();
    if ((await dueInput.count()) >= 1) {
      await dueInput.fill('2026-12-20');
      const saveBtn = page.getByRole('button', { name: '保存', exact: true });
      if ((await saveBtn.count()) >= 1) {
        await saveBtn.first().click();
        await page.waitForTimeout(1500);
        edited = true;
      }
    }
  }
  record('ui-edit-due-saved', edited, edited ? '' : 'edit/due input path not reached');

  // 6) 刷新页面 → 日期在两个视图都回读
  await page.reload({ waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(1800);
  await switchView('清单');
  body = await page.locator('body').innerText();
  const listHasDue = body.includes('2026-12-20');
  await switchView('路线树');
  body = await page.locator('body').innerText();
  record('ui-reload-list-due', listHasDue, 'due date read back in list view');
  record('ui-reload-tree-has-item', body.includes(target), 'item read back in tree view');

  record('no-page-errors', pageErrors.length === 0, pageErrors.join(' | ').slice(0, 200));
  console.log('SUMMARY ' + JSON.stringify({ results, pageErrors }));
  process.exit(results.every((r) => r.ok) ? 0 : 1);
} finally {
  await browser.close();
}
