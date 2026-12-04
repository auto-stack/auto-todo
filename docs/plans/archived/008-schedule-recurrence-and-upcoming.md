---
plan_id: TODO-008
status: archived
feature_name: 日程安排、重复规则与近期视图
author: [Codex]
created_at: 2026-12-04
updated_at: 2026-12-04
plan_revision: 1
depends_on: ["TODO-007"]
current_step: 4
total_steps: 4
supersedes_spec_components: []
new_spec_components: [docs/specs/todo/schedule-recurrence.md]
touched_goals: []
affects: [src/back, src/front, tests/basic, docs/specs/todo/schedule-recurrence.md]
---

# TODO-008：日程安排、重复规则与近期视图

## 0. 变更摘要

在保持 `schema_v = "2"` 向后兼容的前提下，为工作项增加 `recurrence`（`daily|weekly|monthly`）与 `next_occurrence_id` 幂等滚转机制、严格服务端墙钟日期计算、日程区间查询与改期端点，以及工作台「近期 7 天」（`upcoming`）范围与重复规则编辑。

## 1. 目标

1. `work_items` 表增量扩展 `recurrence` 与 `next_occurrence_id`，现有 `v2` 数据库无损自动升级。
2. 当具备有效 `recurrence` 与 `due_date` 且 `next_occurrence_id == 0` 的工作项转为 `done` 时，单事务原子生成下一期 `todo` 工作项；重开后再完成不重复生成。
3. 提供 `GET /api/items/scheduled`、`PUT /api/items/:id/schedule` 与 `POST /api/items/scheduled`，严格校验 `YYYY-MM-DD` 墙钟日期（含闰年与月末夹紧）。
4. 工作台新增「近期 7 天」范围、新建/编辑重复规则选择、日程徽章与快捷 `+1天` 改期。

## 2. 架构方案

全部修改在 `D:/autostack/auto-todo` 独立 `main`。服务端掌握唯一墙钟时钟与日历算法（`repository.at`），前端仅以纯函数做 `today + 7` 展示计算。在 `ensure_v2_kanban_extensions` 中检测并增量 `ALTER TABLE work_items ADD COLUMN`；滚转逻辑封装为 `maybe_spawn_recurrence_on(db, item_id)` 并在 `update_item`、`move_item`、`update_todo` 与后续 `fp_set_done` 的 `BEGIN IMMEDIATE` 事务内统一复用。

## 3. 技术栈

AutoLang `.at`、AutoUI（Vue + VM 双端）、SQLite 单写者（`BEGIN IMMEDIATE` + `VACUUM INTO`）。

## 4. 需求分析与背景调查

- 授权范围：2026-12-04 用户指令「规划AutoTodo的下一阶段设计，路线和计划文档，然后实施」。
- 基线说明：`01-autotodo-work-items.md §6` 将重复提醒留待后续议题；当前 `work_items` 仅有 `due_date` 文本字段且无区间查询接口或重复生成能力。

## 5. 详细设计

- **数据库**：`work_items` 增补 `recurrence TEXT NOT NULL DEFAULT ''` 与 `next_occurrence_id INTEGER NOT NULL DEFAULT 0`；保持 `schema_v = "2"` 与 `extra_table_count` 白名单兼容。
- **日期与滚转规则**：
  - `is_valid_ymd` 校验格式与每月真实天数（含闰年 2 月 29 日）。
  - `daily`：+1 天；`weekly`：+7 天；`monthly`：同日顺延一月并夹紧至目标月最后一天（`2026-01-31 → 2026-02-28`、`2024-01-31 → 2024-02-29`）。
  - `PUT /api/items/:id/schedule` 拒绝 `recurrence != ""` 但 `due_date == ""`（`recurrence_requires_due`）、非法规则（`invalid_recurrence`）、非法日期（`invalid_date`）与版本冲突（`stale_revision`）。
  - `GET /api/items/scheduled(from_date, to_date)` 返回 `[from_date, to_date]` 闭区间内原生非看板工作项（`board_id=''` 且非 `git:`）。
- **前端**：左侧导航新增「近期 7 天」（`upcoming`，过滤 `status != 'done' && due_date >= today && due_date <= today+7`）；新建与编辑区增加重复规则胶囊（`不重复|每天|每周|每月`）；详情面板支持 `+1天` 快捷顺延。

### 规范增量

| delta_id | 动作 | 目标 | 规则变化 | 理由 | 验收 |
|---|---|---|---|---|---|
| SD-01 | add | docs/specs/todo/schedule-recurrence.md | 定义 `recurrence`/`next_occurrence_id`、墙钟日期校验、幂等完成滚转、区间查询与「近期 7 天」语义 | 补齐日程与重复能力并为日历联动提供底座 | AC-01～04 |

## 6. 测试设计

新增 `tests/basic/verify_schedule_recurrence.py`（API + Vue + VM，`over-10s=0`）。

| 用例 | 输入、实际入口与预期 | 归属 |
|---|---|---|
| V-01 | API：`daily`/`weekly`/`monthly` 滚转（含 `2024-01-31→2024-02-29` 闰年与 `2026-01-31→2026-02-28` 非闰年）；`done→todo→done` 幂等仅生成 1 条后继；`GET /api/items/scheduled` 闭区间与非法/倒置日期拒绝；`PUT /api/items/:id/schedule` 负控。 | T-01/T-03，AC-01/AC-02 |
| V-02 | 既有 `v2` 数据库无新列时打开并读写，验证自动增量升级且既有数据零丢失。 | T-01/T-03，AC-01 |
| V-03 | Vue + VM 双端：创建每周重复项，验证「近期 7 天」过滤、标记完成自动生成 `+7 天` 下一期并跨重载保留，点击 `+1天` 正确顺延。 | T-02/T-03，AC-03 |

## 7. 验收标准

| ID | owner_stage | 可观察结果 |
|---|---|---|
| AC-01 | work | `schema_v=2` 自动升级、日期校验与 `scheduled`/`schedule` 端点通过 API 正负控。 |
| AC-02 | work | 重复项完成原子滚转在闰年/月末与重开幂等场景下 100% 准确。 |
| AC-03 | work | 「近期 7 天」、重复规则选择与 `+1天` 顺延在 Vue 与 VM 双端通过，既有回归全绿。 |
| AC-04 | review | 独立复审验证边界日期、幂等滚转与 `docs/specs/todo/schedule-recurrence.md`。 |
| AC-05 | merge | 规范晋升 `canonical`，Plan 归档并更新路线图。 |

## 8. 执行步骤

执行前如宿主提供原生 TODO 工具，先登记以下任务 ID：

- [x] T-01 落地增量日程字段、墙钟日历算法、幂等滚转与 API 端点
  - owner_stage: work。已在 `src/back/{repository.at,db.at,api.at,work_items_fp.at}` 落地 `recurrence`/`next_occurrence_id`、月末夹紧滚转及 `scheduled`/`schedule` 端点。对应 AC-01、AC-02。
- [x] T-02 落地「近期 7 天」范围、重复规则 UI 与快捷顺延
  - owner_stage: work。已在 `src/front/{types.at,workbench_view.at,workbench_store.at,app.at}` 完成。对应 AC-03。
- [x] T-03 编写并执行 `verify_schedule_recurrence.py` 与全量回归
  - owner_stage: work。`verify_schedule_recurrence.py` 通过 API 5/5（`max=0.372s`）、Vue 4/4（`max=1.536s`）、VM 4/4（`max=1.456s`），`over-10s=0`。对应 AC-01～03。
- [x] T-04 撰写规范、独立复审与归档
  - owner_stage: review/merge。`0e6595b` 复审通过，规范 `docs/specs/todo/schedule-recurrence.md` 已晋升为 `canonical` 并归档本计划。对应 AC-04、AC-05。

## 9. 复审记录

- `stage: review` · `outcome: pass` · 绑定提交：`0e6595b9d291c80b7e8300bc268a85c4f94860cc`
  - 验证证据：`verify_schedule_recurrence.py` API 5/5（`max=0.372s`）、Vue 4/4（`max=1.536s`）、VM 4/4（`max=1.456s`），`over-10s=0`；`verify_workbench_v2.py --api-only` 6/6（`max=0.205s`）；`verify_kanban_migration.py --api-only` 15/15（`max=0.126s`）；`verify_work_items_featurepack.py --api-only` 10/10（`max=2.068s`）。
  - 边界与负控：闰年/平年月末夹紧（`2024-01-31→2024-02-29`、`2026-01-31→2026-02-28`）、`done→todo→done` 幂等不重复生成、无截止日期重复拒写（`recurrence_requires_due`）、`invalid_recurrence`/`invalid_date`/`stale_revision` 均实测通过。

## 10. 待澄清事项

无阻塞项。
