# Spec：日程安排、重复规则与近期视图（TODO-008 SD-01）

> 状态：canonical（由 [TODO-008](../../plans/archived/008-schedule-recurrence-and-upcoming.md) 交付与归档；交付提交 `0e6595b`）。
> 本规范补充 [work-items.md](work-items.md)。

## 1. 增量存储与自动升级

- 在保持 `schema_v = "2"` 与既有 `extra_table_count` 白名单不变的前提下，`work_items` 表增量增加两列：
  - `recurrence TEXT NOT NULL DEFAULT ''`（`"" | "daily" | "weekly" | "monthly"`）；
  - `next_occurrence_id INTEGER NOT NULL DEFAULT 0`（已生成的下一期工作项 ID，0 表示尚未滚转）。
- 打开既有 `v2` 数据库时，`ensure_v2_kanban_extensions` 自动检测并 `ALTER TABLE` 补齐缺失列，既有数据零丢失。

## 2. 服务端墙钟日期校验与重复滚转

- 所有日期均采用墙钟 `YYYY-MM-DD` 字符串，不引入时区或前端时钟：
  - `is_valid_ymd` 校验格式、1..12 月及每月真实天数（含闰年 2 月 29 日）。
  - `daily`：+1 天；`weekly`：+7 天；`monthly`：同日顺延一月并夹紧至目标月最后一天（如 `2026-01-31 → 2026-02-28`、`2024-01-31 → 2024-02-29`）。
- **幂等原子滚转**：`maybe_spawn_recurrence_on(db, item_id)` 在写事务（`BEGIN IMMEDIATE`）内执行，涵盖 `PUT /api/items/:id`、`PUT /api/items/:id/move`、`PUT /api/todos/:id` 与 `POST /api/fp/v1/set-done`：
  - 仅当 `status == "done"`、`recurrence ∈ {"daily","weekly","monthly"}`、`due_date` 合法且 `next_occurrence_id == 0` 时，原子创建下一期 `status="todo"` 工作项并回写 `next_occurrence_id`。
  - 已滚转的工作项即便被重开（`todo`）后再次完成（`done`），因 `next_occurrence_id > 0` 绝不重复生成。

## 3. 日程与改期端点契约

| 方法 | 路径 | 请求体 / 查询参数 | 响应与错误码 |
|---|---|---|---|
| POST | `/api/items/scheduled` | `kind`, `title`, `parent_id`, `due_date`, `recurrence` | `ItemResult`；`invalid_kind` / `blank_input` / `invalid_recurrence` / `invalid_date` / `recurrence_requires_due` |
| PUT | `/api/items/:id/schedule` | `due_date`, `recurrence`, `expected_rev` | `ItemResult`；`invalid_recurrence` / `invalid_date` / `recurrence_requires_due` / `stale_revision` / `source_readonly` |
| GET | `/api/items/scheduled` | `?from_date=YYYY-MM-DD&to_date=YYYY-MM-DD` | `ItemsResult`（仅原生非看板工作项，按 `due_date ASC, sort_order ASC, id ASC`）；非法或倒置区间返回 `invalid_date` |

## 4. 工作台「近期 7 天」与重复交互

- 左侧范围导航新增「近期 7 天」（`upcoming`），过滤 `status != "done" && due_date != "" && due_date >= today && due_date <= today + 7`。
- 新建行与详情编辑支持选择 `不重复 | 每天 | 每周 | 每月`，三视图行/卡展示重复徽章，详情面板提供 `+1天` 快捷顺延。
