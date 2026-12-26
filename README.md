# auto-todo

AutoTodo Pro（v2.1 Commercial GA）——使用 AutoLang / AutoUI 开发的专业事务与项目管理工作台，面向日常个人效率与中小型研发项目规划：

- **六大专业子视图共享同一工作项内核**：概览仪表盘（Overview）、多层级路线树（Roadmap Tree）、四列专业看板（Kanban Board）、GTD 结构化清单（Task List）、系统日程规划（Calendar & Schedule）与里程碑时间线（Timeline Gantt），并完整保留原生手动板与多仓 Git 只读计划板。
- **专业项目管理与商业级打磨（v2.1）**：项目空间（Projects）、工作项开始/截止日期、标签与预估/实际工时、子检查清单（Sub-Checklists）、依赖/贡献防环关系、`daily`/`weekdays`/`weekly`/`monthly` 重复滚转、实时秒级 `MM:SS` 番茄专注倒计时（支持暂停/继续与自动落账）、软删除回收站与 Toast 一键「撤销恢复」、空库一键场景模板（个人 GTD / 软件发布 / 季度 OKR）、`Ctrl+K`/`Esc` 全局快捷键、多行 Markdown 备注与 JSON 快照导入导出。
- **系统级日历双向集成**：内嵌 AutoCalendar 官方组件包 `calendarfp 0.1.0`（`MiniCalendarWidget` + `FpCalendarAgendaPanel`），并通过 `calendar.fpack/1` fail-closed 代理实现工作项一键「排入系统日历」与同屏双向日程规划。
- **AutoOS 统一主题样式系统**：完整消费 `vendor/themes`（`Auto` / `Solarized` × `Light` / `Dark` + 5 品牌强调色）与 `vendor/stylekit`，零硬编码色板，原生支持 Vue Web 与 ACE 桌面双端一致渲染。

设计文档与 6 张全套高保真子界面设计图见 [AutoTodo Pro 架构与系统级日历设计](docs/design/03-autotodo-pro-workbench-and-system-calendar.md)（早期阶段见 [Phase 1 设计](docs/design/01-autotodo-work-items.md)、[Phase 2 设计](docs/design/02-autotodo-phase2-workbench-and-schedule.md) 与 [产品路线图](docs/roadmap-v0.6.md)）。
通用 TodoMVC 教学示例见 [AutoUI Demo](../auto-ui/examples/ui/013-todo/README.md)。

更新：2026-12-26。**AutoTodo v2.1 Commercial GA** 已完成全量开发、实机浏览器 QA 与双端验收：
- 软删除回收站（`trash_items`）+ Toast 一键「撤销恢复」与彻底清理/清空；
- 原生 AutoUI 实时秒级番茄钟倒计时（`timer { FocusTick (every_ms: 1000, when: .focus_active) }`，`MM:SS` 跳秒、暂停/继续、到期自动计入 `actual_min`）；
- 纯净空库首启保留不变，新增 3 套一键场景模板（`personal_gtd` / `software_release` / `quarterly_okr`）；
- 全局 `Ctrl+K` / `Esc` 快捷键、`⌘K` 斜杠指令提示与多行 `<textarea>` 备注/快照编辑器。

更新：2026-12-25。**TODO-010（AutoTodo Pro v2.0 专业工作台与系统级日历集成）** 已完成设计、实施与全量验证：
- 规范见 [pro-workbench-and-calendar.md](docs/specs/todo/pro-workbench-and-calendar.md)；
- 后端 `schema_v=2` 100% 增量扩展（`todo_projects`、`item_checklists`、`work_items` 排期/项目/标签/工时列、`calendar_proxy.at`）；
- `auto-calendar` 同步实现 `calendar.fpack/1` 系统级日历受管接口并完成跨进程实测联调。

更新：2026-12-04。[TODO-006](docs/plans/archived/006-work-items-featurepack.md) 已交付并归档：
发布 `work-items.fpack/1` 受管服务与 `workitemsfp 0.1.0` 构建期嵌入式行动项面板，并在 [auto-notes](../auto-notes/docs/specs/notes/work-items-panel.md) 完成跨端验证，现行规范见 [work-items-featurepack.md](docs/specs/todo/work-items-featurepack.md)。

更新：2026-12-04。[TODO-005](docs/plans/archived/005-kanban-board-migration.md) 已交付并归档：
支持 AutoKanban 手动板原子迁移与回执（`POST /api/kanban/import-manual`）及多仓 Git 计划板只读投影与原文回访，现行规范见 [kanban-migration.md](docs/specs/todo/kanban-migration.md)。

更新：2026-12-02。[TODO-004](docs/plans/archived/004-work-items-and-multi-view.md) 已交付并归档：
原生工作项存储（`schema_v=2`）+ v1 老库可恢复升级 + 三视图工作台。现行规范见
[work-items.md](docs/specs/todo/work-items.md)（工作项内核与多视图）与
[basic-capabilities.md](docs/specs/todo/basic-capabilities.md)（兼容面与升级映射）。

更新：2026-11-03。001已交付归档/r2、7/7（真实CRUD、稳定ID、SQLite恢复）。
002（独立启动、进程隔离与双端回归）已实施交付：验证入口只按 spawn 树清理本次进程
（不再按端口/命令行/进程名杀任何进程），补独立冷准备与真实双端重开后再编辑回归；
终审修复轮闭项 F-01..F-03（外来数据库拒绝零写入、端口三类处置、预算文案对齐）。
本轮交付基线（修复后字节）：`--api-only` 51/51、`--profile vue` 78/78、
`--profile vm` 73/73、`--profile vue --cold-prep` 78/78（退出码 0；
另有并存一个存活实例的整门复跑 51/51）。

## 运行

安装对应版本的 `auto` CLI 后，从本仓根执行：

```sh
auto run
auto run -r vm
```

前端端口：`17814`。后端端口：`17815`。

存储（TODO-004 起 `schema_v=2`）：SQLite 单文件库，默认
`%APPDATA%/auto-todo/data/todos.db`；`AUTO_TODO_DATA` 可整体覆盖数据目录
（测试隔离用）。新库为空、无演示种子；每次成功变更后写 `todos.db.bak` 快照，
主库损坏时自动从备份恢复，双损坏时明确报错且原件不动。测试故障注入：
`AUTO_TODO_FAULT=write_fail|commit_fail|after_commit_fail`。

首页直接进入 AutoTodo 工作台（左：全部工作项/收件箱/今天；中：路线树/看板/清单
切换；右：详情，可编辑标题、日期、状态与删除）。旧 `/api/todos` 端点保持原语义，
由同一存储的 `kind='action'` 项承载；首启 v1 老库自动升级，升级前原件留在
`todos.db.v1.bak`，失败返回 `upgrade_failed` 且可重试。

## 验证入口（TODO-001/002/004/010）

```sh
python3 tests/verify_pro_workbench_api.py -v       # v2.1 Pro 后端 + 项目/子清单/回收站/场景模板 + 跨进程 calendar.fpack/1 实时联动（6/6）
python3 tests/ace_acceptance.py -v                 # ACE 原生桌面全量验收（含 Pro/Phase 4/v2.1 回收站与模板，7/7）
python tests/basic/verify_basic.py --profile vue   # API 全量 + v1 升级 + 关系 + 隔离 + Vue 真实 UI（Playwright）
python tests/basic/verify_basic.py --profile vm    # API 全量 + v1 升级 + 关系 + 隔离 + VM 真实 UI（AutoUI MCP）
python tests/basic/verify_basic.py --api-only      # API/升级/关系/存储/恢复/故障/schema/隔离/负控电池
python tests/basic/verify_basic.py --profile vue --cold-prep   # TD-01：清本仓自有生成物后冷首启
```

TODO-004 用例对应：V-01 = `upgrade_battery`（旧 ID/原文/完成态保留、快照、水位、
重开无重复、外来 v1 零写入）；V-02 = `relations_battery`（父子/依赖/贡献正反例与
重启一致）；V-03 = `ui_drive.mjs workbench` / `vm_drive.py workbench`（同一 ID 跨
三视图、换列与改日期回读）；V-04 = `create` 模式 + 既有独立启动/重开回归。

前置：`auto` CLI（默认 `D:/autostack/auto-man/target/debug/auto.exe`，可用
`AUTO_CLI` 覆盖）、node + npx playwright 缓存（`PLAYWRIGHT_MODULE` 可显式指定
playwright 入口）。入口实起后端与两端真实界面，逐项输出 PASS/FAIL，退出码 0/1。

进程与端口边界（TODO-002 起）：验证入口对进程的终止只按本次 spawn 树授权
（`taskkill /T` 于自有属根＋被观测的后端叶），端口只作观测——不杀端口属主、
不按进程名/命令行杀进程；端口三类处置：被进程占用＝受控失败（属主诊断，不重扫）、
OS 动态保留段＝换下一随机候选（有界并记录）、可绑定即用；坏工具/启动停滞均
受控失败（非零退出＋诊断），重试只收割自有树。`--cold-prep` 只清理本仓自有
gitignored 生成物（`gen/`、`rust-workspace/`、`.auto/`），框架共享 target 永不清理；
检测到疑似他人实例在跑时拒绝执行。运行边界规范见
[standalone-runtime.md](docs/specs/todo/standalone-runtime.md)。

## 来源与组合

来源提交、路径与文件 hash 见 `SOURCE-IMPORT.json`。首次导入提交保留在 `source-sync` 分支；完整 v0.5 恢复后从该基线导入差异，再与产品开发线合并。

AutoOS 通过 [`apps/auto-todo`](https://github.com/auto-stack/auto-os/tree/main/apps/auto-todo) submodule 固定本仓版本；教学 Demo 保留在来源仓。

已有测试随源导入；端口与平台相关测试需要按本仓配置准备运行环境。安装/启动与双端完整功能验收是不同检查项。

## 基本能力补齐计划（2026-10-29）

[TODO-001：待办任务持久化与重启恢复](docs/plans/archived/001-durable-todos.md) 为本app的基础能力执行合同，已实施并通过双端验证（见其 §9 执行记录与 [能力决策](docs/plans/evidence/001/capability-decision.md)）。
总状态与前置见 [AutoOS B类总跟踪表](https://github.com/auto-stack/auto-os/blob/main/docs/plans/b-apps-basic-capabilities.md)。基础能力通过后再考虑Linux；A类统一等待 auto-os-distro 完成 Nix＋COSMIC 基础，后续增强另会话。

开发使用独立 clone `D:/autostack/auto-todo` 的 main；AutoOS 内对应子模块仅固定已交付提交，流程见 [App开发与子模块](https://github.com/auto-stack/auto-os/blob/main/docs/design/strategy/app-submodule-workflow.md)。


## 已交付：TODO-002 独立启动与进程隔离（2026-11-03）

[TODO-002：独立启动、进程隔离与双端回归](docs/plans/archived/002-standalone-process-isolation.md) 已实施交付并归档（7/7；工作/复审/merge 记录见其 §9）。交付内容：

- 验证入口进程清理收口为 spawn 树归属（移除 `kill_stale_backends`/`kill_port`），旁观实例与无关端口监听者隔离有常驻 oracle；
- `--cold-prep` 独立冷准备模式（清自有生成物后冷首启，实测冷就绪约 248s，预算 600s）；
- TD-01..04 落进既有 verify_basic 门：独立身份/数据根、端口冲突受控失败、强杀重开后真实 UI 再编辑（vue 经 Playwright、vm 经 AutoUI MCP 行内 ✓ 提交）、坏 schema 零写入与故障解除后继续写入、坏工具负控总门非零；
- Spec 增量：[standalone-runtime.md](docs/specs/todo/standalone-runtime.md)（新增）与 [basic-capabilities.md](docs/specs/todo/basic-capabilities.md) §5（追加运行边界与当前证据）。

应用业务源码本轮零改动（`.at` 产品源与生成物语义沿 001）。已知环境观察沿 001 登记（VM UI 间歇退出、键盘 Enter 焦点路由），不阻塞验收。Linux 仍 WAIT_DISTRO_M1。

[路线图](docs/roadmap-v0.6.md) · [现实现规范](docs/specs/todo/basic-capabilities.md)。开发与顺序复审在D:/autostack/auto-todo独立clone main，一app一写入者；不在OS组合子模块开发，不建junction/symlink。各app独立验收后由统一OS计划装配。

日期/提醒/项目与同步不在已交付范围。

## 主题（auto-os/PLAN-056 接入）

本产品已接入 AutoUI **官方主题包**正式消费面（2026-11-03，PLAN-056 T-02）：

- `vendor/themes` 为 UI 管理渠道发布的固定版本快照（`themes` 0.2.0，内容
  digest `9fa07742dc68aa5377ae06cb2d966386002063f184c515b6c5dddf8a6bef838e`），
  经 `pac.at` `dep themes` 消费；快照不可二次编辑、非第二权威源。
- 主合同在 **auto-os/PLAN-056**：本产品 pac 无 `theme` 键 = **follow 宿主**
  （宿主策略完整快照 > 本 `design` 默认 > legacy 回退）；`src/front/app.at`
  `design { theme: "Auto", mode: "light" }` 为独立默认腿——本产品原为纯浅色
  TodoMVC（无 dark_mode 位），静态 light 保现默认语义，`use themes.themes:
  Auto` 注册收集链（C-11 合同）。视图全为语义 token 类，族内明暗由 token
  切换承接。


当前 SDK 私有清理返回类型对齐见 [TODO-003](docs/plans/archived/003-current-sdk-cleanup-return-type.md)，由 [AutoOS PLAN-054](../auto-os/docs/plans/054-basic-apps-unified-assembly.md) 验证共同工具链实际消费。
