# Spec：Work Items Service 与嵌入式行动项面板（TODO-006 SD-01）

> 状态：canonical（由 [TODO-006](../../plans/archived/006-work-items-featurepack.md) 建立，`auto-todo` `35104d4` / `85c0a98`、`auto-notes` `cc807be`；由 [TODO-009](../../plans/archived/009-calendar-work-items-featurepack.md) 扩展，交付 `auto-todo` `5d77e9a0beb65d43d258f291d4f723cc9be371ab`、`auto-calendar` `74e04bdd052c62ff16dea09ff51407490a856341`）。
> 更新：2026-12-04 · 本规范补充 [work-items.md](work-items.md) 与 [kanban-migration.md](kanban-migration.md)。

## 1. 服务接口与就绪探针

- 能力 ID：`work-items`；冻结接口版本：`work-items.fpack/1`；默认受管端口：`17815`（与 `auto-todo` 后端共用单实例与同一 SQLite 数据根）。
- 健康探针：
  - `GET /api/health` 与 `POST /api/fp/v1/health` 返回：`{"status":"ok","interface":"work-items.fpack/1","data_root":"<abs>"}`。
- FeaturePack v1 端点（`POST`，请求/响应均为 JSON 信封）：
  - `POST /api/fp/v1/query`：返回当前 `scope` 关联的工作项列表 `items[]` 与可关联的原生工作项候选 `candidates[]`（排除已关联项与 `git:`/他方受管项）。
  - `POST /api/fp/v1/create`：幂等创建 `kind="action"`、`source_ref=scope` 的原生工作项，并在 `fp_item_refs` 记录引用上下文（`ref_title`、`ref_locator`）。
  - `POST /api/fp/v1/link`：幂等关联已有原生工作项到 `scope`；拒绝 `git:` 只读项与他方未授权 `scope` 项。
  - `POST /api/fp/v1/set-done`：幂等 + `expected_rev` 条件更新完成态（`todo` ↔ `done`）；拒绝 `git:` 只读项与未绑定当前 `scope` 的工作项。当 `scope == "calendar:schedule"` 时允许操作原生带 `due_date` 项，并在转 `done` 时触发 `maybe_spawn_recurrence_on` 原子滚转下一期重复项。
  - `POST /api/fp/v1/get`：按 `scope` 与 `item_id` 读取受权工作项详情。
  - `POST /api/fp/v1/receipt`：按 `(principal, operation_id)` 查询已提交回执（`committed` 返回原项与 `replayed=true`；未观测返回 `status="not_observed"`）。
  - `POST /api/fp/v1/query-schedule`（`TODO-009` 增量）：按闭区间 `[from_date, to_date]` 查询原生非看板（`board_id == ""`）到期工作项，`op="query_schedule"`、`scope="calendar:schedule"`；日期非法返回 `invalid_date`。
  - `POST /api/fp/v1/schedule-create`（`TODO-009` 增量）：幂等创建带 `due_date` 与可选 `recurrence` 的原生工作项并写入 `fp_item_refs`，`op="schedule_create"`。
  - `POST /api/fp/v1/reschedule`（`TODO-009` 增量）：幂等 + `expected_rev` 修改到期日（允许 `calendar:schedule` 操作原生带 `due_date` 项），拒绝 `git:` 只读项（`source_readonly`）与非法日期（`invalid_date`）。
  - `POST /api/fp/v1/unlink`（`TODO-009` 增量）：幂等移除 `fp_item_refs(item_id, scope)` 绑定并清理同源 `source_ref`，保留工作项本体不删除；解绑后原消费方再次写入返回 `permission_denied`。

## 2. 按 App 授权与只读保护

- 策略文件解析序：`TODO_FP_POLICY` 环境变量 → `<data_dir>/fp-policy.json`（UTF-8 无 BOM，按请求实时读取）。
  - 策略文件缺失、空或格式非法时**默认全拒绝**（deny-all），返回 `permission_denied`，零写入。
  - 每个授权条目格式：`{ "cred": "<hex>", "principal": "<name>", "app_id": "<id>", "operations": [...], "scopes": [...] }`。
- 校验顺序（全部在打开数据库写入之前执行，失败零写入）：
  1. `interface_version == "work-items.fpack/1"`（否则 `unsupported_version`）；
  2. `cred` 非空且命中 `entries[]`（否则 `permission_denied`）；
  3. `op ∈ entry.operations`（否则 `permission_denied`）；
  4. `scope` 非空且精确匹配 `entry.scopes`（如 `note:<id>`，否则 `permission_denied`）；
  5. 对 `link` / `set-done` 目标工作项：`source_ref` 以 `git:` 开头时返回 `source_readonly`（零修改）；非原生/非本策略 `scopes` 目标返回 `permission_denied`。

## 3. 幂等、并发冲突与 Additive Schema

- 在保持 `schema_v = "2"` 不变的前提下，`todos.db` 增量增加两张表：
  - `fp_item_refs(item_id, scope, ref_title, ref_locator, principal, created_at)`（联合主键 `(item_id, scope)`）；
  - `fp_receipts(principal, operation_id, op_kind, payload_hash, item_id, rev, response_json, created_at)`（联合主键 `(principal, operation_id)`）。
- 同一 `(principal, operation_id)` 且 `payload_hash` 一致时返回原响应并标记 `replayed=true`（不重复建项或推进 `rev`）；同键异载荷返回 `operation_conflict`。
- `set-done` 在 `BEGIN IMMEDIATE` 事务内校验 `expected_rev`；不匹配时回滚并返回 `stale_revision` 与 `current_rev` + 最新项快照。

## 4. 构建期 UI 组件包（`workitemsfp 0.2.0`）

- 包路径：`src/front/components/`（`pac.at` + `package.at` + `fp_work_items_panel.at` + `fp_schedule_tasks_panel.at`），`name: "fpack"`, `version: "0.2.0"`, `namespace: "workitems"`。
- `FpWorkItemRow`、`FpWorkItemsPanel`（保持 `0.1.0` 接口不变，纯 props/回调驱动，零 store、零直接网络依赖）：
  - Props：`scope`, `note_title`, `draft_title`, `items`, `candidates`, `loading`, `error_msg`, `open_hint`, `on_draft_edit`, `on_create`, `on_toggle_done`, `on_link_existing`, `on_open_todo`, `on_retry`, `on_close`。
  - 内部消息 `msg { DraftEdit(str), Create, ToggleDone(int), LinkExisting(int), OpenTodo, Retry, Close }` 在 `on { ... }` 均声明转发臂，确保 Vue 与 VM（Iced）双端一致触发宿主回调。
- `FpScheduleTaskRow`、`FpScheduleTasksPanel`（`0.2.0` 新增，供 `auto-calendar` 等日程宿主使用）：
  - Props：`date_label`, `draft_title`, `tasks`, `loading`, `error_msg`, `on_draft_edit`, `on_create`, `on_toggle_done`, `on_reschedule_next_day`, `on_retry`。
  - 内部消息 `msg { DraftEdit(str), Create, ToggleDone(int), RescheduleNextDay(int), Retry }` 在 `on { ... }` 均声明转发臂，确保 Vue 与 VM（Iced）双端一致。
- 来源回访：AutoTodo 工作台对 `source_ref` 为 `note:*` 的工作项显示「打开来源」按钮（`OpenItemSource`），展开展示上下文 `scope` 与源文档标题。
