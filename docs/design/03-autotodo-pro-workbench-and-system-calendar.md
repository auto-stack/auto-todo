# AutoTodo 产品设计 v2.0：专业事务与项目管理工作台 + 系统级日历能力

> 状态：active-design（2026-12-25，基于 [01-autotodo-work-items.md](01-autotodo-work-items.md)、[02-autotodo-phase2-workbench-and-schedule.md](02-autotodo-phase2-workbench-and-schedule.md) 及已升级的 [AutoCalendar CALENDAR-004](../../../auto-os/apps/auto-calendar/docs/design/01-autocalendar-product-design.md) 全面升级）。
> 现行基线：[work-items.md](../specs/todo/work-items.md) · [schedule-recurrence.md](../specs/todo/schedule-recurrence.md) · [kanban-migration.md](../specs/todo/kanban-migration.md) · [work-items-featurepack.md](../specs/todo/work-items-featurepack.md) · [theme-adoption.md](../specs/theme-adoption.md)。

---

## 1. 现状诊断与业界一流产品对标

### 1.1 当前阶段与差距分析

`auto-todo` 在 Phase 1（`TODO-004`–`006`）与 Phase 2（`TODO-007`–`009`）已经打下了坚实的工程内核：单写者 SQLite `schema_v=2` 持久化与恢复、多层级工作项（目标/路线图/里程碑/Plan/Phase/行动项）、防环依赖与贡献关系、手动板与只读 Git 计划板迁移、重复规则幂等滚转，以及 `work-items.fpack/1` 跨应用服务（供 AutoNotes 与 AutoCalendar 消费）。

但站在「**AutoOS 一流日常事务与专业项目管理应用**」的产品标准审视，现有界面与能力仍有明显差距：
1. **视图维度仍偏基础**：仅有路线树、简陋看板、平面清单，缺少**项目概览与每日聚焦仪表盘**、**日程排期月历视图**与**里程碑时间线/甘特视图**，无法统筹全局进度、按日期可视化排程或检视项目排期。
2. **项目管理维度单薄**：缺少**项目空间（Projects）**归类、**子检查清单（Checklists）**、**标签（Tags）**、**起止日期（Start/Due Date）**、**预估工时（Effort Estimate）**、**P0–P3 视觉优先级体系**与**快速一键勾选完成**。
3. **尚未引入系统级日历与日程能力**：`AutoCalendar` 已升级至 `CALENDAR-004` 并沉淀出 `calendarfp 0.1.0`（`MiniCalendarWidget` + `FpCalendarAgendaPanel`），但 `AutoTodo` 侧既未嵌入通用迷你月历与当日系统日程面板，也未通过 `calendar.fpack/1` 双向消费系统日历事件或一键将任务「排入系统日历」。
4. **AutoOS 统一主题样式系统未完全发挥**：虽已声明 `dep themes`，但 `app.at` 仍写死静态 `mode: "light"`、未引入 `Solarized` 族与深浅模式/强调色持久化、未接入 `stylekit`，存在 44 处重复长内联样式、62 条 `else-if` 链与 2 个死样式配方。
5. **缺少数据可移植能力**：尚不支持 Markdown / JSON 工作空间导出与 JSON 快照导入。

### 1.2 业界一流 Todo 与项目管理软件能力矩阵

对标 **Linear、Todoist、Things 3、TickTick（滴答清单）、Asana / Notion Projects**，确立 AutoTodo Pro Workbench v2.0 能力标杆：

| 能力维度 | Linear / Jira | Todoist / Things 3 / TickTick | Notion Projects / Asana | AutoTodo 现状（v1.1） | AutoTodo Pro v2.0 升级目标 |
|---|---|---|---|---|---|
| 空间与导航 | Team / Project / Views / My Issues | 收件箱 / 今天 / 即将到来 / 清单 / 标签 | Workspace / Projects / Smart Views | 收件箱 / 今天 / 近期7天 / 全部 + 看板 | **智能 GTD 视图（含高优/已完成）+ 可建项目空间（色标+计数）+ 嵌入式迷你月历 + 手动/Git 看板空间** |
| 核心视图矩阵 | List / Board / Roadmap Timeline | List / Board / Calendar | Overview / List / Board / Calendar / Timeline | 路线树 / 看板 / 清单（3 视图） | **概览仪表盘 / 路线树 / 专业看板 / GTD 清单 / 日历日程排程 / 时间线甘特（6 视图共享身份）** |
| 任务与项目属性 | 优先级/标签/周期/工时/子任务/阻塞 | 优先级色标/标签/子清单/重复/快速录入 | 开始与截止日期/标签/进度条/关联 | 标题/状态/截止日/P0-P2/重复/备注 | **项目归属 + P0–P3 色标 + 标签 + 起止日期 + 预估工时 + 持久化子检查清单（进度条）+ 依赖阻塞 + 工作日/日/周/月重复** |
| 日历与时间块 | Cycle 视图 | 内置日历视图 + 外部日历双向同步 | 日历视图 + 时间线 | 仅文本日期 + `+1天` | **系统级日历联动：`calendarfp` 侧栏迷你月历 + 统一任务/日程月历画布 + `FpCalendarAgendaPanel` + `calendar.fpack/1` 双向同步与「排入系统日历」** |
| 每日聚焦与操作效率 | 快捷状态切换 / 全局筛选 | 顶部快捷录入 / 一键勾选 / 逾期分拣 | 仪表盘 KPI + 一键改期 | 需打开表单逐项编辑 | **清单顶部快录栏 + 行内一键完成 + 详情页状态/优先级/日期胶囊一键切换 + 概览页逾期分拣** |
| 主题与设计系统 | 极致 Light/Dark 语义体系 | 清爽自适应明暗主题 | 统一工作区主题 | 静态 `light`、未用 `stylekit` | **AutoOS 官方 `themes`（Auto / Solarized × Light/Dark + 5 强调色持久化）+ `stylekit` + 参数化 `style` 配方 + `enum`/`is`** |
| 跨应用生态与数据安全 | Web/API | 插件生态 | 数据库关联 | `work-items.fpack/1` + SQLite v2 | **保留全部 SQLite v2 恢复与 `work-items.fpack/1` + 新增 `calendar.fpack/1` 双向联动 + Markdown/JSON 导入导出** |

---

## 2. 系统级日历与日程能力架构（System-Level Calendar Mesh）

将日历与日程管理沉淀为 **AutoOS 系统级基础设施**，由 `auto-calendar`（`016-calendar`）与 `auto-todo`（`013-todo`）形成双向对称的 FeaturePack 服务与组件网格：

```mermaid
flowchart LR
    subgraph UI["构建期共享 UI 组件包（零网络/零 Store 耦合）"]
        CFP["calendarfp 0.1.0\nMiniCalendarWidget\nFpCalendarAgendaPanel"]
        WFP["workitemsfp 0.2.0\nFpWorkItemsPanel\nFpScheduleTasksPanel"]
    end

    subgraph TODO["AutoTodo (013-todo · :17815)"]
        TUI["AutoTodo Pro 6视图工作台"]
        TAPI["SQLite v2 工作项/项目/清单引擎\n+ work-items.fpack/1"]
        CPROXY["calendar_proxy.at\n(fail-closed 受管代理)"]
    end

    subgraph CAL["AutoCalendar (016-calendar · :17821)"]
        CUI["AutoCalendar 4视图工作台"]
        CAPI["本地日程 v2 引擎\n+ calendar.fpack/1 (新增)"]
        WPROXY["work_items_proxy.at\n(fail-closed 受管代理)"]
    end

    TUI --> CFP
    CUI --> CFP
    CUI --> WFP
    TUI --> CPROXY -->|"POST /api/fp/v1/*\nCALENDAR_FP_CRED"| CAPI
    CUI --> WPROXY -->|"POST /api/fp/v1/*\nWORK_ITEMS_FP_CRED"| TAPI
```

### 2.1 `calendar.fpack/1` 系统级日历服务契约（落地于 `auto-calendar`）

与 `work-items.fpack/1` 严格同律，新增于 `auto-calendar/src/back/calendar_fp.at` 与 `api.at`：
- **健康探针**：`GET /api/health` 与 `POST /api/fp/v1/health` → `{"status":"ok","interface":"calendar.fpack/1","data_root":"<abs>"}`。
- **按请求授权（fail-closed）**：读取 `CALENDAR_FP_POLICY` 或 `<data_dir>/fp-policy.json`；缺失、空或非法一律默认拒绝（`permission_denied`），绝不越权读写；处于 `recovery_unproven` 时所有写端点返回 `recovery_unproven`。
- **受管端点**：
  - `POST /api/fp/v1/query-range`：按 `[from_date, to_date]` 查询展开后的日程事件列表（`op="query_range"`，作用域 `calendar:read` 或 `calendar:agenda`）。
  - `POST /api/fp/v1/quick-create`：幂等创建日程事件（支持 `operation_id` 幂等回执与同键异载 `operation_conflict` 保护，`op="quick_create"`，作用域 `calendar:write` 或 `calendar:agenda`）。
  - `POST /api/fp/v1/get`：按 `event_id` 获取单条日程详情（`op="get"`）。
  - `POST /api/fp/v1/receipt`：按 `(principal, operation_id)` 查询已提交幂等回执（`op="receipt"`）。

### 2.2 `AutoTodo` 消费系统级日历能力

1. **UI 组件复用（`calendarfp 0.1.0`）**：
   - `vendor/calendarfp` 固定消费 `calendarfp 0.1.0` 快照（与 `vendor/themes`、`vendor/stylekit` 一致，确保独立仓与 AutoOS 子模块构建路径 100% 一致）。
   - 左侧导航栏常驻 `MiniCalendarWidget`，显示当前月工作项到期密度点，点击日期即可定位/切换日程视图。
   - 概览页与日程视图右侧嵌入 `FpCalendarAgendaPanel`，展示选中日系统日程并支持快捷新建日程。
2. **服务端代理（`src/back/calendar_proxy.at`）**：
   - 读取 `CALENDAR_FP_URL > 016_CALENDAR_DAEMON > CALENDAR_DAEMON > http://127.0.0.1:17821` 与 `CALENDAR_FP_CRED`（不落盘、不透传给前端）。
   - 暴露 `POST /api/v1/calendar/range` 与 `POST /api/v1/calendar/quick-create`，内置健康探针校验 `interface == "calendar.fpack/1"`。
   - **严格故障隔离**：系统日历未启动或未授权时，仅在 `FpCalendarAgendaPanel` 内展示清晰错误与「重试」按钮，AutoTodo 自身的任务排程月历与全部项目管理功能 100% 离线可用。
3. **任务一键「排入系统日历」**：
   - 在详情检查器、概览聚焦与日程视图中，点击任意工作项的 `排入日历`，即可按该工作项的标题、日期（缺省用今天）与预估工时自动在 AutoCalendar 中生成对应时间块日程。

---

## 3. 信息架构与六大子界面设计

全屏三栏桌面工作台严格遵循 AutoOS 统一设计语言（`vendor/themes` `Auto` / `Solarized` 语义 token + `vendor/stylekit` 共享配方）：

| 子界面 | 视图键 | 核心价值与高频交互 | 设计图 |
|---|---|---|---|
| 1. 项目概览与每日聚焦 | `overview` | KPI 指标卡 + 总体交付进度 + 今日聚焦/逾期分拣 + 活跃项目健康度 + 右侧系统日程面板 | [原图](assets/v2-01-overview-dashboard.png) |
| 2. 路线树与目标层级 | `tree` | Goal→Roadmap→Milestone→Plan→Phase→Action 多级树、聚合进度、阻塞/优先级/标签徽章、右侧富检查器与子检查清单 | [原图](assets/v2-02-roadmap-tree.png) |
| 3. 专业项目看板 | `board` | 4 列工作流看板（含优先级色条、项目色点、标签、子清单进度、工时、列底快录）+ 完整保留原生手动板与 Git 只读计划板 | [原图](assets/v2-03-kanban-board.png) |
| 4. GTD 高效清单 | `list` | 顶部快捷录入栏（标题+优先级+日期+项目）+ 逾期预警/进行中/已完成分组 + 行内一键完成与 `+1天` 顺延 | [原图](assets/v2-04-task-list-gtd.png) |
| 5. 系统日历与日程排程 | `calendar` | 7×6 月历画布同时呈现工作项到期与 AutoCalendar 系统日程 + 右侧选中日到期任务与 `FpCalendarAgendaPanel` 双向排期 | [原图](assets/v2-05-calendar-schedule-planner.png) |
| 6. 里程碑时间线与暗色主题设置 | `timeline` + 设置抽屉 | 横向多周项目时间线/甘特排期（今日标线、进度条、里程碑标识、阻塞告警）+ AutoOS 统一主题族/明暗/强调色/导入导出设置抽屉 | [原图](assets/v2-06-timeline-and-dark-theme.png) |

### 3.1 项目概览与每日聚焦仪表盘（Overview）

![AutoTodo 项目概览与每日聚焦仪表盘](assets/v2-01-overview-dashboard.png)

- **KPI 指标带**：总工作项数、进行中数、今日到期/聚焦数、逾期与阻塞告警数，下方配整体交付完成率进度条。
- **今日聚焦 & 逾期分拣区**：列出高优先级与今日/逾期任务，支持一键勾选完成、`+1天` 顺延与 `排入日历`。
- **项目健康度网格**：按项目卡片展示项目色条、已完成/总数进度、P0/P1 数量与阻塞项计数，点击卡片直接切入该项目上下文。
- **右侧系统日程区**：挂载 `FpCalendarAgendaPanel`，让用户在一个视野内统筹「今天要做的事（Todo）」与「今天要开的会/时间块（Calendar）」。

### 3.2 路线树与富详情检查器（Roadmap Tree & Inspector）

![AutoTodo 路线树与富详情检查器](assets/v2-02-roadmap-tree.png)

- 多级缩进与展开/折叠，区分 6 类工作项图标，展示项目色标、优先级胶囊（`P0` 玫红 / `P1` 琥珀 / `P2` 天蓝 / `P3` 中性）、标签芯片、子项聚合进度（`done/total 已交付`）、子检查清单进度（`✓ 2/3`）、阻塞徽章、重复规则与截止日期。
- 行内一键完成复选按钮，支持在当前选中节点下快速新增子项。
- 右侧富检查器：状态胶囊直切、优先级胶囊直切、项目指派、起止日期 + 快捷日期（今天/明天/`+1天`/下周一）、重复规则、预估工时、标签编辑、**持久化子检查清单（进度条 + 勾选 + 增删）**、一键「排入系统日历」、父项与依赖/贡献关系管理、备注与来源回访。

### 3.3 专业项目看板（Pro Kanban Board）

![AutoTodo 专业项目看板](assets/v2-03-kanban-board.png)

- 4 列清晰状态流（待开始 / 进行中 / 待复审 / 已交付），带状态色点、计数与列底快捷加卡入口。
- 卡片呈现左优先级色条、项目色标、标签、子检查清单进度、阻塞标记、工时估算、截止日期（逾期醒目提示）以及上下排序/跨列推进按钮。
- 100% 保留原生手动板与多仓 Git 只读计划板（Drafting / Executing / Execution Done / Reviewed / Archived + 原文回访 + 来源诊断）。

### 3.4 GTD 高效清单（Structured Task List）

![AutoTodo GTD 高效清单](assets/v2-04-task-list-gtd.png)

- 顶部快录栏：输入标题 + 快捷日期（今天/明天）+ 优先级（P0–P3）+ 回车立即创建至当前范围/项目。
- 智能三分组：**逾期提醒**（自动高亮过期未完成项）、**进行中与下一步**、**已完成**；支持行内勾选一键完成（触发重复规则幂等滚转）、`+1天` 快捷顺延、优先级与项目标签清晰呈现。

### 3.5 系统级日历联动与日程规划（Calendar & Schedule Planner）

![AutoTodo 系统级日历联动与日程规划](assets/v2-05-calendar-schedule-planner.png)

- 左侧边栏常驻 `MiniCalendarWidget` 与图层开关（`工作项到期` / `系统日程`）。
- 中央 7×6 月历网格支持翻月/回今日与周一/周日起始；每个日期格同时呈现当日到期工作项胶囊与 AutoCalendar 系统日程色条，超限时显示 `+N 更多`。
- 右侧双分区面板：上半区展示选中日到期工作项并支持快速新建当日任务/勾选完成/`+1天`/排入日历；下半区嵌入 `FpCalendarAgendaPanel` 直连 `calendar.fpack/1` 管理当日系统日程。

### 3.6 里程碑时间线与统一主题设置（Timeline & Dark Theme Drawer）

![AutoTodo 里程碑时间线与暗色主题设置](assets/v2-06-timeline-and-dark-theme.png)

- **时间线/甘特视图**：以选定基准周为窗口（支持 2 周 / 4 周跨度与翻周/回今天），按起止日期横向绘制工作项进度条，无开始日期的节点按截止日以里程碑菱形标记呈现，垂直标示「今天」参考线。
- **AutoOS 统一外观与系统设置抽屉**：
  - 主题族：`Auto` / `Solarized`（经 `vendor/themes` 注册消费，保持 `pac.at` 缺省 `theme` 键以遵循 PLAN-056 宿主跟随策略）；
  - 明暗模式：`Light` / `Dark`（绑定于根 `App` widget 的 `dark_mode` 模型位并持久化至 `preferences.json`）；
  - 5 组品牌强调色：`Indigo` / `Ocean` / `Emerald` / `Coral` / `Amber`；
  - 默认启动视图（6 视图可选）与周起始日（周一/周日）；
  - 系统级日历服务连接诊断；
  - **数据导入导出**：一键导出 Markdown 任务清单或完整 JSON 快照，支持粘贴 JSON 快照导入原生项目与工作项。

---

## 4. 数据模型与向后兼容契约

### 4.1 SQLite `schema_v = "2"` 无损增量扩展

严格保持 `meta.schema_v = "2"`、v1 自动升级路径（`todos.db.v1.bak`）、外来数据库纯读拒绝（零写入）以及损坏库备份恢复（`todos.db.bak`）全部不变式：
1. `work_items` 表增量列（由 `ensure_v2_kanban_extensions` 自动 `ALTER TABLE` 补齐，既有数据零丢失）：
   - `project_id TEXT NOT NULL DEFAULT ''`
   - `start_date TEXT NOT NULL DEFAULT ''`
   - `tags TEXT NOT NULL DEFAULT ''`
   - `estimate_min INTEGER NOT NULL DEFAULT 0`
2. 白名单增量表（纳入 `extra_table_count` v2 白名单，仍拒绝任何外来表）：
   - `todo_projects(id, name, color, icon, description, archived, sort_order, created_at)`
   - `item_checklists(id, item_id, title, done, sort_order)`
3. 重复规则扩展：`recurrence ∈ {"", "daily", "weekdays", "weekly", "monthly"}`（`weekdays` 跳过周六/周日自动滚转至下一个工作日）。

### 4.2 Axum `#[api]` 零破坏与增量端点

- **全部既有端点签名 100% 不变**（`/api/todos*`、`/api/items`、`/api/items/:id`、`/api/items/:id/move`、`/api/items/:id/details`、`/api/items/:id/schedule`、`/api/items/scheduled`、`/api/preferences`、`/api/boards*`、`/api/git-boards*`、`/api/fp/v1/*`）。
- **新增端点**：
  - `POST /api/items/pro`：富工作项创建（含项目、优先级、起止日期、重复、标签、工时、备注）。
  - `PUT /api/items/:id/planning`：一次性更新规划元数据（`project_id`, `start_date`, `due_date`, `tags`, `estimate_min`, `priority`, `recurrence`, `notes`, `expected_rev`）。
  - `GET /api/projects`、`POST /api/projects`、`PUT /api/projects/:id`、`DELETE /api/projects/:id`。
  - `GET /api/checklists`、`POST /api/items/:id/checklists`、`PUT /api/checklists/:cid`、`DELETE /api/checklists/:cid`。
  - `GET /api/preferences/workbench`、`PUT /api/preferences/workbench`（与 `GET/PUT /api/preferences` 共用 `<data_dir>/preferences.json`，完整保留 `initial_view` 兼容）。
  - `GET /api/export/markdown`、`GET /api/export/json`、`POST /api/import/json`。
  - `POST /api/v1/calendar/range`、`POST /api/v1/calendar/quick-create`（系统日历受管代理）。

### 4.3 `autoui-style` 代码质量目标

重构前端架构与模块划分，确保静态审计与四层验证全绿：
- `dep themes` + `dep stylekit` + `dep calendarfp` 全量接入；
- `zombie_dark_ifs == 0`、`dead_recipes == 0`、零 view-class 字段落入 store；
- 核心离散状态（如 `ViewMode`, `ScopeKind`, `PriorityLevel`, `FilterKind`）使用强类型 `enum` + `is` 模式匹配；
- 消除大段重复内联样式，统一沉淀为参数化 `style` 配方与 `stylekit` 组合；
- 四层验证全通过：`audit_autoui.py` + `auto-ui-tool gen-vue` + `vite build` + `ace_acceptance.py` + 新增后端 HTTP 集成验收（含 `calendar.fpack/1` 跨服务双向联动实测）。
