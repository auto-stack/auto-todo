---
plan_id: TODO-007
status: archived
feature_name: 工作台深化、关系编辑与入口偏好
author: [Codex]
created_at: 2026-12-04
updated_at: 2026-12-04
plan_revision: 1
depends_on: ["TODO-006"]
current_step: 4
total_steps: 4
supersedes_spec_components: []
new_spec_components: []
touched_goals: []
affects: [src/back, src/front, tests/basic, docs/specs/todo/work-items.md]
---

# TODO-007：工作台深化、关系编辑与入口偏好

## 0. 变更摘要

补齐工作台高频交互能力：修复「今天」范围过滤缺陷，提供跨树/看板/清单共享的搜索与多维筛选、父项完成度聚合与依赖阻塞徽章、详情面板备注/优先级/重设上级与 `depends`/`contributes` 交互式增删，以及 `GET/PUT /api/preferences` 初始视图偏好解析（承接桌面 `todo.initial_view`）。

## 1. 目标

1. 修复 `workbench_view.at` `in_scope` 中 `"today_str"` 字面量缺陷，使「今天」范围精确显示到期日 `<= today` 且未完成的工作项。
2. 树、看板、清单三视图共享搜索词与筛选态（`all | open | done | blocked | overdue`），并在行/卡上展示父项聚合进度（`done/total 已交付`）与未完成依赖阻塞徽章（`阻塞`）。
3. 详情面板支持编辑 `notes`、`priority`（`""|P0|P1|P2`）、重设 `parent_id`（服务端防环校验）及交互式增删 `depends` / `contributes` 关系。
4. 提供 `GET/PUT /api/preferences` 读写 `initial_view`（`tree|board|list`），启动时按 `AUTO_TODO_INITIAL_VIEW` → `<data_dir>/preferences.json` → 桌面 `todo.initial_view` → `"tree"` 自动切入目标视图。

## 2. 架构方案

在 `D:/autostack/auto-todo` 独立 `main` 开发与验证。保持 `POST /api/items` 与 `PUT /api/items/:id` 现有参数签名不变（避免 Axum 反序列化破坏既有调用方），以增量端点 `PUT /api/items/:id/details`、`GET /api/preferences`、`PUT /api/preferences` 承接新写/读能力；在 `update_item` 内增强 `parent_id` 祖先防环校验。前端派生计算留在 `workbench_view.at` 纯函数，所有 `sel_*` 选中投影在 `workbench_store.at` 全部选区刷新块同步更新。

## 3. 技术栈

AutoLang `.at`、AutoUI（Vue + VM 双端）、SQLite 单写者（`BEGIN IMMEDIATE` + `VACUUM INTO`）、Playwright + `auto-ui-tool.exe`。

## 4. 需求分析与背景调查

- 授权范围：基于 2026-12-04 用户指令「规划AutoTodo的下一阶段设计，路线和计划文档，然后实施」，覆盖 `D:/autostack/auto-todo` 工作台与 `docs/specs/todo/work-items.md` 规范更新。
- 现状取证（`auto-todo@cb99beb`）：
  - `src/front/workbench_view.at:201` 误写 `if scope_key == "today_str"`，导致「今天」筛选永远返回 `true`。
  - `src/front/workbench_store.at` 已有 `AddDepends` / `AddContributes` / `RemoveLink` 消息但 `app.at` 详情面板未暴露增删 UI。
  - `PUT /api/items/:id` 已接受 `parent_id` 但缺少祖先链防环检查；`notes` 与 `priority` 仅在手动板卡编辑中可改，普通工作项详情不可编辑。
  - `PLAN-092` 写入了桌面 `todo.initial_view = "board"`，`auto-todo` 尚无启动读取与偏好持久化端点。

## 5. 详细设计

- **后端**：
  - `PUT /api/items/:id/details(id, notes, priority, expected_rev)` → `ItemResult`：校验 `priority ∈ {"", "P0", "P1", "P2"}`（否则 `invalid_priority`）、`expected_rev`（否则 `stale_revision`）、原子更新并备份。
  - `update_item` 中当 `parent_id > 0` 时校验 `parent_id != id`、父项存在（`parent_not_found`）及祖先无环（`cycle_detected`）。
  - `GET /api/preferences` / `PUT /api/preferences(initial_view)` → `PreferencesResult { ok, err_code, initial_view, source }`：按 `AUTO_TODO_INITIAL_VIEW` → `<data_dir>/preferences.json` → `AUTO_OS_DESKTOP_STORAGE` / `%APPDATA%/auto-os/desktop-storage.json` `"todo.initial_view"` → `"tree"` 解析；`PUT` 校验 `initial_view ∈ {"tree", "board", "list"}`（否则 `invalid_view`）并原子写入 `<data_dir>/preferences.json`。
- **前端**：
  - `workbench_view.at` 修复 `scope_key == "today"`；新增 `matches_query_and_filter`、`is_item_blocked`、`child_done_count`、`rollup_label`、`link_rows_for`、`link_candidates_for`、`parent_candidates_for`。
  - `workbench_store.at` 在 `Init` 读取 `get_preferences()` 切入初始视图；新增 `search_query`、`filter_mode`、`sel_notes`、`sel_priority`、`sel_rollup`、`sel_blocked_label`、`sel_link_rows`、`sel_link_candidates`、`sel_parent_candidates`、`edit_parent`、`link_picker_open`、`link_picker_kind`。
  - `app.at` 增加搜索框、筛选胶囊（`全部|未完成|已交付|阻塞|逾期`）、行/卡聚合与阻塞徽章、详情编辑区（备注/优先级/上级选择）与关系添加/移除按钮。

### 规范增量

| delta_id | 动作 | 目标 | 规则变化 | 理由 | 验收 |
|---|---|---|---|---|---|
| SD-01 | modify | docs/specs/todo/work-items.md | 补充「今天」精确过滤、搜索筛选、父项聚合、依赖阻塞、防环重设上级、详情编辑与 `initial_view` 偏好规则 | 工作台深化与承接 PLAN-092 `LD-09` | AC-01～04 |

## 6. 测试设计

新增 `tests/basic/verify_workbench_v2.py`（API + Vue + VM 三门，单用例 `<= 10s`，`over-10s=0`）。

| 用例 | 输入、实际入口与预期 | 归属 |
|---|---|---|
| V-01 | API：`PUT /api/items/:id/details`（正常、`invalid_priority`、`stale_revision`）、`update_item` 重设上级防环（`cycle_detected`）与缺父项（`parent_not_found`）、`GET/PUT /api/preferences`（环境变量、文件持久化、桌面 `todo.initial_view`、`invalid_view`）。 | T-01/T-03，AC-01/AC-04 |
| V-02 | Vue + VM 双端：验证「今天」范围过滤；搜索+筛选在树/看板/清单切换时保持；子项完成更新父项 `done/total`；未完成 `depends` 展示 `阻塞` 并在前驱完成后消除；交互增删 `depends` 并验证环拒绝提示。 | T-02/T-03，AC-02/AC-03 |
| V-03 | 启动时设置 `AUTO_TODO_INITIAL_VIEW=board`（及桌面存储 `todo.initial_view`），验证 Vue 与 VM 首屏直接落入「看板」视图；修改备注/优先级/上级后重载仍持久化。 | T-01/T-02/T-03，AC-03/AC-04 |

## 7. 验收标准

| ID | owner_stage | 可观察结果 |
|---|---|---|
| AC-01 | work | `PUT /api/items/:id/details`、防环重设上级与 `GET/PUT /api/preferences` 契约及负控在 API 门全通过。 |
| AC-02 | work | 「今天」过滤、搜索/筛选、父项聚合进度与依赖阻塞徽章在 Vue 与 VM 双端一致通过。 |
| AC-03 | work | 交互式备注/优先级/上级/关系编辑与 `initial_view` 启动切换在 Vue 与 VM 双端持久化通过，既有回归全绿。 |
| AC-04 | review | 独立上下文绑定交付提交复验负控用例与 `docs/specs/todo/work-items.md` 规范增量。 |
| AC-05 | merge | 规范晋升为 `canonical`，Plan 归档至 `docs/plans/archived/`，路线图与 README 链接零失效。 |

## 8. 执行步骤

执行前如宿主提供原生 TODO 工具，先登记以下任务 ID：

- [x] T-01 扩展工作项详情、重设上级防环与偏好端点
  - owner_stage: work。已在 `src/back/{repository.at,db.at,api.at}` 新增 `PUT /api/items/:id/details` 与 `GET/PUT /api/preferences`，复用 `update_item` 祖先防环校验。对应 AC-01。
- [x] T-02 实现前端视图过滤、聚合阻塞与交互式详情编辑
  - owner_stage: work。已在 `src/front/{types.at,workbench_view.at,workbench_store.at,app.at}` 修复 `today` 范围过滤，落地搜索/筛选、父项聚合进度、依赖阻塞徽章、详情编辑、关系增删与启动偏好切换。对应 AC-02、AC-03。
- [x] T-03 编写并执行 `verify_workbench_v2.py` 双端与回归验证
  - owner_stage: work。`verify_workbench_v2.py` 通过 API 6/6（`max=0.159s`）、Vue 6/6（`max=2.976s`）、VM 6/6（`max=1.917s`），`over-10s=0`；`verify_kanban_migration.py --api-only` 15/15、`verify_work_items_featurepack.py --api-only` 10/10 通过。对应 AC-01～03。
- [x] T-04 更新规范草案、独立复审与归档收口
  - owner_stage: review/merge。`11f32d1` 复审通过，规范 `docs/specs/todo/work-items.md` §7 已晋升为 `canonical` 并归档本计划。对应 AC-04、AC-05。

## 9. 复审记录

- `stage: review` · `outcome: pass` · 绑定提交：`11f32d1de6b2555e3570074fd30a5b170ceb0572`
  - 验证证据：`verify_workbench_v2.py` API 6/6（`max=0.159s`）、Vue 6/6（`max=2.976s`）、VM 6/6（`max=1.917s`），`over-10s=0`；`verify_kanban_migration.py --api-only` 15/15（`max=0.169s`）；`verify_work_items_featurepack.py --api-only` 10/10（`max=2.046s`）。
  - 负控核验：`invalid_priority`、`stale_revision`、`cycle_rejected`（自环/祖先环/依赖环）、`not_found`、`source_readonly`（`git:`）、`invalid_view` 均拒绝且零写入；`AUTO_TODO_INITIAL_VIEW` / `preferences.json` / 桌面 `todo.initial_view` 优先级链与 `today` 过滤缺陷修复均实测通过。

## 10. 待澄清事项

无阻塞项。
