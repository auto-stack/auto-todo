# Spec：AutoTodo Pro 专业工作台与系统级日历集成（TODO-010）

> 状态：active（已实施并通过 API / 跨应用 `calendar.fpack/1` / Vue 生产构建 / ACE 原生桌面全量验收，v2.1 Commercial GA 已就绪）。
> 更新：2026-12-26 · 关联设计：[03-autotodo-pro-workbench-and-system-calendar.md](../../design/03-autotodo-pro-workbench-and-system-calendar.md) · 参照规范：[work-items.md](work-items.md)、[work-items-featurepack.md](work-items-featurepack.md)、[calendar-component-and-featurepack.md](../../../../auto-os/apps/auto-calendar/docs/specs/calendar/calendar-component-and-featurepack.md)。

---

## 1. 存储与兼容不变量（`schema_v = "2"` 增量扩展）

1. **保持 `schema_v = "2"` 不升级破坏**：
   - `work_items` 表按需幂等增量补齐 4 个列：`project_id TEXT NOT NULL DEFAULT ''`、`start_date TEXT NOT NULL DEFAULT ''`、`tags TEXT NOT NULL DEFAULT ''`、`estimate_min INTEGER NOT NULL DEFAULT 0`。
   - 新增白名单业务表：`todo_projects`、`item_checklists`（纳入 `extra_table_count` 白名单，保持 `TODO-001/002` 外来数据库拒绝零写入不变量）。
   - 删除父工作项时级联清理对应 `item_checklists`。
2. **完全兼容既有接口与老库升级**：
   - `todos.db` v1 老库首启仍自动备份 `todos.db.v1.bak` 并升级；
   - 既有的 `/api/todos`、`/api/items*`、`/api/relations*`、`/api/kanban/*`、`/api/fp/v1/*`（`work-items.fpack/1`）全部保持语义兼容。
3. **重复与优先级扩展**：
   - 优先级支持 `P0` / `P1` / `P2` / `P3` 及空值；
   - 重复规则新增 `weekdays`（周一至周五循环，周五完成自动滚转至下周一）。

---

## 2. 新增 REST 契约

| 方法与路径 | 用途 | 关键语义 |
|---|---|---|
| `POST /api/items/pro` | 创建完整专业工作项 | 支持 `project_id`/`start_date`/`due_date`/`priority`/`tags`/`estimate_min`/`recurrence`/`notes` |
| `PUT /api/items/:id/planning` | 更新工作项排期与项目归属 | 携带 `expected_revision` 乐观并发检查，冲突返回 `stale_revision` |
| `GET / POST /api/projects`、`PUT / DELETE /api/projects/:id` | 项目空间 CRUD | 支持颜色标识（`indigo`/`ocean`/`emerald`/`coral`/`amber`），删除项目时所属工作项自动解绑（`project_id = ''`） |
| `GET / POST /api/checklists`、`PUT / DELETE /api/checklists/:id` | 子检查清单 CRUD | 支持按 `item_id` 聚合进度并在详情面板实时勾选 |
| `GET / PUT /api/preferences/workbench` | 完整工作台偏好 | 持久化 `initial_view`（6 视图）、`theme_name`（`Auto`/`Solarized`）、`dark_mode`、`accent_color`、`week_start`；旧 `PUT /api/preferences` 保留其余字段不丢失 |
| `GET /api/export/markdown`、`GET /api/export/json`、`POST /api/import/json` | 导出与快照导入 | Markdown 清单导出与 JSON 完整快照导入导出往返 |
| `POST /api/v1/calendar/range`、`POST /api/v1/calendar/quick-create` | 系统日历代理 | fail-closed 代理至 `auto-calendar` 的 `calendar.fpack/1` 服务 |

---

## 3. 六大专业子视图与交互契约

全屏三栏 AutoOS 桌面工作台（左侧智能 GTD 范围 + `MiniCalendarWidget` + 项目空间 + 看板空间 / 中央六视图画布 / 右侧上下文富详情检查器或设置抽屉）：

1. **概览（`overview`）**：4 项 KPI 指标卡、总体交付完成度条、今日聚焦与高优任务快捷操作（完成 / `+1天` / 一键排入系统日历）、项目健康度进度卡。
2. **路线树（`tree`，无偏好默认首启视图）**：多层级工作项折叠树、子项进度聚合、阻塞/优先级/标签/检查清单徽章。
3. **专业看板（`board`）**：四列工作流（待开始 / 进行中 / 待复审 / 已交付），支持同列上下排序、跨列流转与项目/筛选联动。
4. **结构化清单（`list`）**：顶部快速捕获栏（标题 + 今天 + 优先级）与三段智能分组（逾期提醒 / 下一步 / 已完成）。
5. **系统日程视图（`calendar`）**：7×6 融合月历同屏叠加工作项到期与系统日程（图层独立开关），右侧内嵌 `calendarfp.FpCalendarAgendaPanel` 当日日程面板与当日到期任务快捷排入。
6. **项目时间线（`timeline`）**：2 周 / 4 周 / 季度窗口切换、里程碑菱形标识与任务甘特时间条。

原有 `manual_native` 原生手动板、`lang_plans` Git 只读计划板与桌面 `view mini` 卡片完整保留。

---

## 4. 系统级日历能力集成（`calendarfp 0.1.0` + `calendar.fpack/1`）

- **UI 组件层**：通过 `vendor/calendarfp`（`calendarfp 0.1.0` 快照）复用 `MiniCalendarWidget` 与 `FpCalendarAgendaPanel`。
- **服务通信层**：`src/back/calendar_proxy.at` 按环境变量优先级 `CALENDAR_FP_URL > 016_CALENDAR_DAEMON > CALENDAR_DAEMON > http://127.0.0.1:17821` 发现系统日历服务，使用 `CALENDAR_FP_CRED` 进行 fail-closed 鉴权与 `Idempotency-Key` 幂等回执保护；当系统日历离线或未授权时，AutoTodo 主工作流完全不受影响，仅在日历同步状态与日程面板展示明确提示与重试入口。

---

## 5. AutoOS 统一主题样式系统

- 保持 `vendor/themes`（`themes 0.2.0` 固定快照，PLAN-056 digest 锁定）零修改，`pac.at` 保持省略 `theme` 键以遵守 follow-host 合同；
- 引入 `vendor/stylekit` 并采用全语义 token 类与 59 条零死码扁平 `style` 配方（100% 兼容 Vue 与 ACE 原生桌面双端）；
- 支持 `Auto` / `Solarized` 双官方主题族、`Light` / `Dark` 明暗模式与 5 种品牌强调色，通过设置抽屉即时切换并持久化到 `preferences.json`。

---

## 6. Phase 4（TODO-011）旗舰效率能力增量契约

1. **存储增量（仍保持 `schema_v = "2"`）**：
   - `work_items` 增量列：`actual_min INTEGER NOT NULL DEFAULT 0`、`remind_at TEXT NOT NULL DEFAULT ''`；
   - 新增白名单表：`saved_views`（持久化自定义筛选视图）。
2. **新增 REST 端点**：
   - `POST /api/items/batch`：单事务原子批量更新（完成/改状态/改优先级/改项目/改期/`+1天`/删除，自动跳过 `git:` 只读项）；
   - `POST /api/items/:id/focus-log`：追加专注/番茄钟实际工时至 `actual_min`；
   - `PUT /api/items/:id/reminder`、`GET /api/reminders/due`：自定义提醒设置与到期/逾期提醒收件箱队列；
   - `GET / POST / DELETE /api/saved-views`：自定义筛选视图持久化。
3. **前端与系统装配能力**：
   - 顶栏 `⌘K 智能录入` 命令面板：自然语言短语解析（`今天/明天/后天/下周/YYYY-MM-DD`、`P0-P3`、`#标签`、`15m–4h`）+ 快捷视图指令 + 工作项直达跳转；
   - 批量多选模式（列表/路线树勾选 + 悬浮批量动作栏）；
   - 专注计时器与预估/实际工时统计（概览仪表盘 + 详情检查器 + 顶栏专注胶囊）；
   - 顶栏到期提醒铃铛收件箱 + 详情快捷提醒预设；
   - AutoOS 系统托管清单接入：`auto-os/apps.manifest`（`016-calendar` `calendar.fpack/1` 守护声明与 `013-todo`/`015-notes` 消费凭据）+ `auto-os/scripts/fp_provision_calendar_policy.sh` + `auto-os/docs/specs/communication/calendar-featurepack-hosting.md`。

---

## 7. v2.1 Commercial GA 增量契约

1. **软删除回收站与一键撤销恢复**：
   - 新增白名单表 `trash_items`（保持 `schema_v = "2"` 与 `work_items` 契约 100% 兼容）：删除原生工作项（含单项删除与批量删除）时原子备份至 `trash_items` 后移除；
   - 新增 REST 端点：`GET /api/trash`、`POST /api/trash/:tid/restore`、`DELETE /api/trash/:tid`、`DELETE /api/trash`；
   - 前端左栏新增「回收站」导航与计数徽章、专属回收站管理画布（恢复 / 彻底删除 / 清空回收站），删除后顶部 Toast 自动提供「撤销恢复」按钮。
2. **原生实时番茄专注倒计时**：
   - 根组件注册 AutoUI 原生声明式定时器 `timer { FocusTick (every_ms: 1000, when: .focus_active) }`；
   - 顶栏专注胶囊实时跳秒显示 `MM:SS`，支持 `25m`/`45m`/`15m` 预设启动、`暂停`/`继续`、`记入` 与倒计时归零自动落账至 `actual_min`。
3. **空库一键场景模板（零自动注入）**：
   - 新库首启仍严格保持为空；当原生工作项数为 0 时中央画布自动展示 3 套专业模板卡（`personal_gtd` / `software_release` / `quarterly_okr`），设置抽屉亦支持随时调用；
   - 新增 REST 端点：`POST /api/templates/apply`（原子创建项目、层级工作项、子检查清单与依赖关系）。
4. **键盘效率与多行内容编辑**：
   - 根容器声明 `onkeydown.ctrl.k: .ToggleCmdPalette` 与 `onkeydown.escape: .CloseOverlays`，命令面板内置快捷键与斜杠指令提示；
   - 详情编辑器的备注框与设置抽屉的 JSON 快照导入框升级为多行 `<textarea>`。

---

## 8. 验收矩阵

- `python3 tests/verify_pro_workbench_api.py -v`：6/6（项目/Pro 项/工作日重复、子检查清单级联、偏好与导出导入、跨进程实时 `auto-todo ↔ auto-calendar` `calendar.fpack/1` 联动、Phase 4 批量/专注工时/提醒队列/已保存视图、v2.1 回收站恢复/清理/清空与 3 套场景模板）
- `AUTO_UI_TOOL_BIN=... python3 tests/ace_acceptance.py -v`：7/7（CRUD/隔离/重启持久化、空值与故障保护、v1 老库升级、VM 引擎拒止、Pro 项目+检查清单+深色主题持久化、Phase 4 智能录入+专注工时+已保存视图持久化、v2.1 场景模板导入+删除+撤销恢复持久化）
- `auto-ui-tool gen-vue` + `pnpm exec vite build`：Vue 生产构建 0 错误 + 真实浏览器全 6 视图、实时番茄倒计时、回收站与撤销恢复、多行备注、暗色/Solarized 主题实测通过
- `audit_autoui.py`：`dep themes: 1/1`、`stylekit: 1/1`、`dead_recipes: 0`、`zombie_dark_ifs: 0`、`view_class_fields: 0`
