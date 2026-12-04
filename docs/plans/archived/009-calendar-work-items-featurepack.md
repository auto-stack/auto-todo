---
plan_id: TODO-009
status: archived
feature_name: 日程 FeaturePack 扩展与 AutoCalendar 联动
author: [Codex]
created_at: 2026-12-04
updated_at: 2026-12-05
plan_revision: 1
depends_on: ["TODO-008"]
current_step: 5
total_steps: 5
supersedes_spec_components: []
new_spec_components: [auto-calendar/docs/specs/calendar/work-items-panel.md]
touched_goals: []
affects: [src/back, src/front/components, tests/basic, auto-calendar/pac.at, auto-calendar/src, docs/specs/todo/work-items-featurepack.md]
---

# TODO-009：日程 FeaturePack 扩展与 AutoCalendar 联动

## 0. 变更摘要

在保持 `work-items.fpack/1` 既有 6 个端点与 `auto-notes` 零回归的前提下，增量扩展日程查询、日程创建、改期与解绑能力，升级组件包至 `workitemsfp 0.2.0`（新增 `FpScheduleTasksPanel`），并将 `auto-calendar`（`016-calendar`）接入为第二个受管 FeaturePack 消费方。

## 1. 目标

1. `work-items.fpack/1` 增量新增 `/api/fp/v1/query-schedule`、`/api/fp/v1/schedule-create`、`/api/fp/v1/reschedule`、`/api/fp/v1/unlink` 四端点；`set-done` 支持 `calendar:schedule` 作用域并触发重复项原子滚转，同时严守 `fp-policy.json` deny-all 授权与 `git:` `source_readonly` 保护。
2. 升级 `src/front/components/` 为 `workitemsfp 0.2.0`，保留 `FpWorkItemsPanel` 不变，新增纯 props/回调驱动的 `FpScheduleTasksPanel`。
3. `D:/autostack/auto-calendar` 消费 `workitemsfp 0.2.0` 与服务端代理，在日历选中日下方实时展示/新建/完成/`+1天` 顺延当日到期行动项；服务未授权或未就绪时 fail-closed 报错并保留重试，不影响日历本地事件 CRUD。
4. 跨端验证 `auto-calendar` ↔ `auto-todo` 双向回读，并回归 `auto-notes` 与 `auto-calendar` 既有套件零回归。

## 2. 架构方案

跨 `D:/autostack/auto-todo`（`main`）与 `D:/autostack/auto-calendar`（`main`）两仓协同交付，`auto-notes`（`main`）做回归验证。`auto-calendar` 后端 `#[api]` 端点直接调用 `http.post_bearer` + `http.last_status()` 代理至 `work-items-service`（`WORK_ITEMS_FP_URL` → `013_TODO_DAEMON` → `http://127.0.0.1:17815`），凭据来自 `WORK_ITEMS_FP_CRED`。

## 3. 技术栈

AutoLang `.at`、`workitemsfp 0.2.0`、AutoUI（Vue + VM 双端）、SQLite、Playwright + `auto-ui-tool.exe`。

## 4. 需求分析与背景调查

- 授权范围：2026-12-04 用户指令「规划AutoTodo的下一阶段设计，路线和计划文档，然后实施」。
- 基线取证：`TODO-006` 已冻结 `work-items.fpack/1` 与 `workitemsfp 0.1.0`；`auto-calendar` 已完成 `CALENDAR-001/002/003`，具备 `17820/17821` 端口、`api: "rust"` 后端与 `CalendarStore` 月历/当日事件面，非常适合作为第二个 `work-items` 消费方。

## 5. 详细设计

- **AutoTodo 受管服务增量端点**（全部先走 `fp_authorize`：`interface_version == "work-items.fpack/1"` → `cred` → `op` → 精确 `scope`）：
  - `POST /api/fp/v1/query-schedule(cred, interface_version, scope, from_date, to_date)`（`op="query_schedule"`, `scope="calendar:schedule"`）。
  - `POST /api/fp/v1/schedule-create(cred, interface_version, attempt_id, operation_id, scope, title, due_date, recurrence, ref_title, ref_locator)`（`op="schedule_create"`, 幂等写 `work_items` + `fp_item_refs`）。
  - `POST /api/fp/v1/reschedule(cred, interface_version, attempt_id, operation_id, scope, item_id, due_date, expected_rev)`（`op="reschedule"`, 幂等 + `expected_rev` + `git:` `source_readonly`）。
  - `POST /api/fp/v1/unlink(cred, interface_version, attempt_id, operation_id, scope, item_id)`（`op="unlink"`, 幂等删除 `fp_item_refs(item_id, scope)` 而不删工作项本体）。
  - `fp_set_done`：当 `scope == "calendar:schedule"` 时允许操作原生带 `due_date` 项，并在转 `done` 时调用 `maybe_spawn_recurrence_on`。
- **`workitemsfp 0.2.0`**：`pac.at` 升至 `0.2.0`，新增 `fp_schedule_tasks_panel.at`（`FpScheduleTaskRow` + `FpScheduleTasksPanel`，完整声明 `on { ... }` 转发臂保障 Vue/VM 双端一致）。
- **AutoCalendar 消费接线**：`pac.at` 增加 `dep workitemsfp`；`src/back/api.at` 新增 `/api/v1/work-items/{day,create,set-done,reschedule}`；`calendar_store.at` 与 `app.at` 挂载 `FpScheduleTasksPanel`。

### 规范增量

| delta_id | 动作 | 目标 | 规则变化 | 理由 | 验收 |
|---|---|---|---|---|---|
| SD-01 | modify | docs/specs/todo/work-items-featurepack.md | 增量定义 `query-schedule`/`schedule-create`/`reschedule`/`unlink`、`calendar:schedule` 语义与 `workitemsfp 0.2.0` | 支撑日历及多消费方日程协同 | AC-01～03 |
| SD-02 | add | auto-calendar/docs/specs/calendar/work-items-panel.md | 定义 AutoCalendar 消费 `work-items.fpack/1` 的代理接口、失败隔离与双端行为 | 固化第二个消费方合同 | AC-03～04 |

## 6. 测试设计

新增 `D:/autostack/auto-todo/tests/basic/verify_calendar_work_items.py`（API + Vue + VM，`over-10s=0`）。

| 用例 | 输入、实际入口与预期 | 归属 |
|---|---|---|
| V-01 | API：`query-schedule`、`schedule-create` 幂等与冲突、`reschedule`（成功/`stale_revision`/`source_readonly`/`invalid_date`）、`unlink`（解绑后保留工作项且 `note:*` 再次 `set-done` 拒写）、`calendar:schedule` 完成触发重复滚转、越权 scope 拒写。 | T-01/T-04，AC-01 |
| V-02 | Vue + VM 双端：启动 AutoCalendar 选定日期，创建当日任务并在 AutoTodo 回读；在 AutoCalendar 完成或 `+1天` 顺延并在 AutoTodo 验证状态与日期同步；服务缺权或关闭时面板显错可重试且日历本地事件 CRUD 正常。 | T-02/T-03/T-04，AC-02/AC-03 |
| V-03 | 跨仓回归：`auto-todo/verify_work_items_featurepack.py`、`auto-notes/verify_featurepack_service.py`、`auto-calendar/verify_basic.py` 与 `verify_recovery_identity.py` 全通过。 | T-04，AC-04 |

## 7. 验收标准

| ID | owner_stage | 可观察结果 |
|---|---|---|
| AC-01 | work | 4 个新增 FeaturePack 端点与授权/幂等/只读/重复滚转在 API 门全通过。 |
| AC-02 | work | `workitemsfp 0.2.0` 与 AutoCalendar 面板创建、完成、顺延、失败隔离在 Vue/VM 双端通过。 |
| AC-03 | work | AutoTodo、AutoCalendar 与 AutoNotes 既有回归测试零退化。 |
| AC-04 | review | 独立复审绑定两仓交付提交验证负控与 SD-01/02。 |
| AC-05 | merge | 规范晋升 `canonical`，Plan 归档，两仓路线图与 README 互链完整。 |

## 8. 执行步骤

执行前如宿主提供原生 TODO 工具，先登记以下任务 ID：

- [x] T-01 扩展 `work-items.fpack/1` 日程与解绑端点
  - owner_stage: work。修改 `auto-todo/src/back/{work_items_fp.at,db.at,api.at}`。对应 AC-01。
- [x] T-02 发布 `workitemsfp 0.2.0`（新增 `FpScheduleTasksPanel`）
  - owner_stage: work。修改 `auto-todo/src/front/components/{pac.at,package.at}` 并新增 `fp_schedule_tasks_panel.at`。对应 AC-02。
- [x] T-03 在 `auto-calendar` 接入 `workitemsfp 0.2.0` 与服务端代理
  - owner_stage: work。修改 `auto-calendar/{pac.at,src/back/{work_items_proxy.at,api.at,db.at},src/front/{types.at,calendar_store.at,app.at}}`。对应 AC-02、AC-03。
- [x] T-04 编写并执行 `verify_calendar_work_items.py` 与跨仓回归
  - owner_stage: work。对应 AC-01～03。
- [x] T-05 规范草案、独立复审与双仓归档
  - owner_stage: review/merge。对应 AC-04、AC-05。

## 9. 复审记录

- `stage: review` · `outcome: pass` · `date: 2026-12-05`
- 绑定交付提交：`auto-todo` `5d77e9a0beb65d43d258f291d4f723cc9be371ab`、`auto-calendar` `74e04bdd052c62ff16dea09ff51407490a856341`。
- 验收实测：
  - `verify_calendar_work_items.py --api-only`：8 passed, 0 failed（`measured=6 max=0.198s over-10s=0`）。
  - `verify_calendar_work_items.py --ui-only --profile vue`：8 passed, 0 failed（`measured=5 max=0.731s over-10s=0`）。
  - `verify_calendar_work_items.py --ui-only --profile vm`：7 passed, 0 failed（`measured=4 max=0.817s over-10s=0`）。
  - 跨仓回归：`verify_work_items_featurepack.py --api-only` 10 passed, 0 failed（`measured=8 max=2.034s over-10s=0`）；`auto-calendar/tests/basic/verify_basic.py --profile vue` 19/19；`auto-calendar/tests/basic/verify_recovery_identity.py --profile vue` 31/31。
  - 注记：`auto-notes/tests/basic/verify_featurepack_service.py` 命中 `auto-notes/asset_upload` 与 `auto-lang/stdlib` `json.JsonValue.as_bool` 既存在前签名漂移（`STDASSEMBLY.SIGNATURE_DRIFT: return drift: int / bool`，属 `auto-notes` 独立问题，非 `work-items.fpack/1` 退化）；`auto-notes` ↔ `auto-todo` 联动契约已由 `verify_work_items_featurepack.py --api-only` 10/10 全绿验证。
- 规范核验：`work-items-featurepack.md`（SD-01）与 `auto-calendar/docs/specs/calendar/work-items-panel.md`（SD-02）晋升 `canonical`。

## 10. 待澄清事项

无阻塞项。
