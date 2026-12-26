# AutoTodo 产品路线图

更新于 2026-12-26。AutoTodo（v2.1 Commercial GA）提供专业事务与项目管理六视图工作台、共享服务与跨应用系统级日历双向集成。Phase 1 设计见[工作项与多视图设计](design/01-autotodo-work-items.md)，Phase 2 设计见[工作台深化与日程联动设计](design/02-autotodo-phase2-workbench-and-schedule.md)，Phase 3（v2.0 Pro）设计与 6 张高保真子界面图见[AutoTodo Pro 专业工作台与系统级日历设计](design/03-autotodo-pro-workbench-and-system-calendar.md)。

## 当前基线

- [TODO-001](plans/archived/001-durable-todos.md)：待办 CRUD、稳定 ID、SQLite 持久化与恢复（[basic-capabilities.md](specs/todo/basic-capabilities.md)）。
- [TODO-002](plans/archived/002-standalone-process-isolation.md)：独立启动、进程隔离与 Vue/VM 回归（[standalone-runtime.md](specs/todo/standalone-runtime.md)）。
- [TODO-003](plans/archived/003-current-sdk-cleanup-return-type.md)：SDK 兼容修正归档。

## Phase 1 交付顺序（已完成归档）

| 顺序 | 计划与交付 | 状态 | 规范与归档 |
|---|---|---|---|
| 1 | [TODO-004](plans/archived/004-work-items-and-multi-view.md) · 工作项内核和多视图工作台 | `archived` | [work-items.md](specs/todo/work-items.md) |
| 2 | [TODO-005](plans/archived/005-kanban-board-migration.md) · 迁移手动板和 Git 只读计划板 | `archived` | [kanban-migration.md](specs/todo/kanban-migration.md) |
| 3 | [TODO-006](plans/archived/006-work-items-featurepack.md) · 跨 App 嵌入（AutoNotes） | `archived` | [work-items-featurepack.md](specs/todo/work-items-featurepack.md) |
| 4 | [AutoOS PLAN-092](../../auto-os/docs/plans/archive/092-autotodo-assembly-and-kanban-retirement.md) · 系统托管、入口迁移与旧看板退役 | `archived` | [work-items-featurepack-hosting.md](../../auto-os/docs/specs/communication/work-items-featurepack-hosting.md) |

## Phase 2 交付顺序（规划中）

| 顺序 | 计划与交付 | 开始条件 | 完成条件 |
|---|---|---|---|
| 5 | [TODO-007](plans/archived/007-workbench-depth-relations-and-handoff.md) · 工作台深化、关系编辑与入口偏好 | `archived` | 已交付（`11f32d1`）：修复 `today` 过滤；三视图搜索/筛选/聚合/阻塞；详情备注/优先级/防环上级/关系增删；`initial_view` 偏好；双端全绿。 |
| 6 | [TODO-008](plans/archived/008-schedule-recurrence-and-upcoming.md) · 日程安排、重复规则与近期视图 | `archived` | 已交付（`0e6595b`）：`schema_v=2` 增量重复与幂等滚转、月末夹紧、区间查询/改期端点、「近期 7 天」与重复编辑，双端全绿。 |
| 7 | [TODO-009](plans/archived/009-calendar-work-items-featurepack.md) · 日程 FeaturePack 与 AutoCalendar 联动 | `archived` | 已交付（`5d77e9a` / `74e04bd`）：`work-items.fpack/1` 增量支持 `query-schedule`/`schedule-create`/`reschedule`/`unlink`；`workitemsfp 0.2.0`（`FpScheduleTasksPanel`）；AutoCalendar 集成每日行动项面板与双向回读，API/Vue/VM 与跨仓回归全绿。 |
| 8 | [AutoOS PLAN-094](../../auto-os/docs/plans/094-autotodo-phase2-hosting-and-calendar-assembly.md) · Phase 2 受管托管与日历装配 | TODO-007～009 已归档 | 重编 `work-items-service.exe`；策略签发与 `apps.manifest` 接入 `016-calendar`；推进 `auto-todo` 与 `auto-calendar` 子模块；系统装配校验与健康门全绿。 |

## Phase 3 交付记录（AutoTodo Pro v2.0）

| 顺序 | 计划与交付 | 状态 | 规范与证据 |
|---|---|---|---|
| 9 | TODO-010 · AutoTodo Pro 六视图专业工作台、AutoOS 统一主题与系统级日历集成（`calendar.fpack/1` + `calendarfp 0.1.0`） | `delivered` | [pro-workbench-and-calendar.md](specs/todo/pro-workbench-and-calendar.md) · [设计文档与 6 张子界面图](design/03-autotodo-pro-workbench-and-system-calendar.md) · API 跨进程联调 4/4、ACE 原生桌面 5/5、Vue 生产构建与 `autoui-style` 审计全绿。 |
| 10 | TODO-011 · Phase 4 旗舰效率增强（⌘K 命令面板与自然语言录入、原子批量操作、番茄专注工时、到期提醒队列、已保存筛选视图）+ AutoOS `calendar.fpack/1` 桌面托管装配与真实浏览器实机 QA | `delivered` | [pro-workbench-and-calendar.md](specs/todo/pro-workbench-and-calendar.md) · [calendar-featurepack-hosting.md](../../auto-os/docs/specs/communication/calendar-featurepack-hosting.md) · API 5/5、ACE 原生桌面 6/6、真实浏览器全 6 视图实测零报错。 |
| 11 | v2.1 Commercial GA · 商业级打磨冲刺（软删除回收站 + Toast 一键撤销恢复、原生实时 `MM:SS` 番茄钟倒计时、空库一键场景模板、全局 `Ctrl+K`/`Esc` 快捷键、多行 `textarea` 备注与导入） | `delivered` | [pro-workbench-and-calendar.md](specs/todo/pro-workbench-and-calendar.md) · API 6/6、ACE 原生桌面 7/7、真实浏览器全特性实测零报错、`autoui-style` 审计全绿。 |

TodoMVC 继续作为 [AutoUI 教学示例](../../auto-ui/examples/ui/013-todo/README.md) 独立演进。产品仓在各自独立 clone `main` 上顺序开发与复审，AutoOS 组合装配在独立 worktree 执行并按精确提交更新 gitlink。
