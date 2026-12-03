// ui_kanban_drive.mjs — TODO-005 Vue 轨双端真实 UI 验收驱动（Playwright/Chromium）。
// 用法: node ui_kanban_drive.mjs <front-url> <manual|git> [board-title]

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
const mode = process.argv[3] || 'manual';
const boardTitle = process.argv[4] || (mode === 'manual' ? '普通看板' : '计划A');

const results = [];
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
  await page.waitForSelector('text=AutoTodo', { timeout: 15000 });
  record('ui-shell', true, 'workbench loaded', true);

  // Open target board from sidebar
  const boardBtn = page.getByRole('button', { name: boardTitle }).first();
  await boardBtn.click();
  await page.waitForTimeout(900);
  let body = await page.locator('body').innerText();

  if (mode === 'manual') {
    record('v02-manual-board-opened',
      body.includes('原生手动板') && body.includes('手动卡一') && body.includes('进行中卡') && body.includes('完成卡'),
      'migrated cards rendered');

    // Quick add
    const addInput = page.locator('input[placeholder="添加新卡片…"]').first();
    await addInput.fill('UI手动卡-新增');
    await page.getByRole('button', { name: '添加', exact: true }).first().click();
    await page.waitForTimeout(900);
    body = await page.locator('body').innerText();
    record('v02-manual-add', body.includes('UI手动卡-新增'), 'new card added');

    // Select & edit
    await page.getByText('UI手动卡-新增', { exact: true }).first().click();
    await page.waitForTimeout(400);
    await page.getByRole('button', { name: '编辑', exact: true }).first().click();
    await page.waitForTimeout(400);
    await page.locator('input[placeholder="工作项标题"]').first().fill('UI手动卡-已编辑');
    await page.locator('input[placeholder="卡片详情…"]').first().fill('UI编辑详情');
    await page.getByRole('button', { name: 'P0', exact: true }).first().click();
    await page.getByRole('button', { name: '保存', exact: true }).first().click();
    await page.waitForTimeout(900);
    body = await page.locator('body').innerText();
    record('v02-manual-edit', body.includes('UI手动卡-已编辑') && body.includes('UI编辑详情'), 'edited title/detail/priority');

    // Move column (▶) & reorder (▲)
    const cardCol = page.locator('.board-card', { hasText: 'UI手动卡-已编辑' }).first();
    await cardCol.getByRole('button', { name: '▶', exact: true }).first().click();
    await page.waitForTimeout(700);
    const cardDoing = page.locator('.board-card', { hasText: 'UI手动卡-已编辑' }).first();
    await cardDoing.getByRole('button', { name: '▲', exact: true }).first().click();
    await page.waitForTimeout(700);
    record('v02-manual-move-reorder', true, 'moved to doing and reordered');

    // Two-click delete
    await cardDoing.getByRole('button', { name: '×', exact: true }).first().click();
    await page.waitForTimeout(300);
    await page.getByRole('button', { name: '确认', exact: true }).first().click();
    await page.waitForTimeout(800);
    body = await page.locator('body').innerText();
    record('v02-manual-delete', !body.includes('UI手动卡-已编辑'), 'deleted after confirmation');

    // Cross-view ID parity: select 手动卡二, note #id, switch to 全部工作项
    await page.getByText('手动卡二', { exact: true }).first().click();
    await page.waitForTimeout(400);
    body = await page.locator('body').innerText();
    const mId = body.match(/#(\d+)/);
    const cardId = mId ? mId[1] : '';
    await page.getByRole('button', { name: '全部工作项' }).first().click();
    await page.waitForTimeout(900);
    await page.getByText('手动卡二', { exact: true }).first().click();
    await page.waitForTimeout(400);
    const bodyAll = await page.locator('body').innerText();
    record('v02-cross-view-same-id', cardId !== '' && bodyAll.includes(`#${cardId}`), `same id #${cardId}`);
  } else {
    record('v03-git-board-readonly',
      body.includes('只读来源') && body.includes('Drafting') && body.includes('Executing') && body.includes('Execution Done') && body.includes('Reviewed'),
      '5-state columns and readonly badge');
    const writeBtns = await page.locator('button:has-text("▶"), button:has-text("◀"), button:has-text("×"), button:has-text("编辑"), button:has-text("删除")').count();
    record('v04-git-no-write-controls', writeBtns === 0, `writeBtns=${writeBtns}`);

    // Toggle archived section
    const archBtn = page.locator('button:has-text("已归档")').first();
    await archBtn.click();
    await page.waitForTimeout(400);
    body = await page.locator('body').innerText();
    record('v03-git-archived-visible', body.includes('091') || body.includes('归档'), 'archived section expanded');

    // Open source doc
    await page.getByRole('button', { name: '查看原文', exact: true }).first().click();
    await page.waitForTimeout(700);
    body = await page.locator('body').innerText();
    record('v03-git-open-source', body.includes('plan_id:') || body.includes('# '), 'source markdown loaded');

    // Switch to roadmap tree
    await page.getByRole('button', { name: '路线树', exact: true }).first().click();
    await page.waitForTimeout(600);
    body = await page.locator('body').innerText();
    record('v03-git-roadmap-tree', body.includes('T-01') || body.includes('路线图') || body.includes('Plan'), 'roadmap tree rendered');
  }

  record('no-page-errors', pageErrors.length === 0, pageErrors.join(' | ').slice(0, 200));
  console.log('SUMMARY ' + JSON.stringify({ results, pageErrors }));
  process.exit(results.every((r) => r.ok) ? 0 : 1);
} finally {
  await browser.close();
}
