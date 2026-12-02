---
plan_id: TODO-004
status: archived
feature_name: 工作项内核与 AutoTodo 多视图重做
author: [Codex]
created_at: 2026-12-02
updated_at: 2026-12-02
plan_revision: 1
depends_on: []
current_step: 5
total_steps: 5
supersedes_spec_components: [docs/specs/todo/basic-capabilities.md]
new_spec_components: [docs/specs/todo/work-items.md]
touched_goals: []
affects: [src/back, src/front, pac.at, tests/basic]
---

# TODO-004：工作项内核与 AutoTodo 多视图重做

## 0. 变更摘要

将独立产品的 TodoMVC 外观升级为 AutoTodo 工作台，交付原生工作项存储与路线树、看板、清单。以[产品设计](../../design/01-autotodo-work-items.md)和[路线图](../../roadmap-v0.6.md)为目标。

## 1. 目标

1. 旧用户升级后能看到全部待办、完成状态和稳定身份，能够继续编辑或完成。
2. 同一范围内可切换路线树、原生看板和清单，并定位同一工作项。
3. TodoMVC 通用教学体验由 [AutoUI Demo](../../../../auto-ui/examples/ui/013-todo/README.md)承载。首批以 Windows 本地 Vue/VM 双轨验收，后续工作由 [TODO-005](../005-kanban-board-migration.md)、[TODO-006](../006-work-items-featurepack.md)及 OS 装配计划分步承担。

## 2. 架构方案

`src/back/api.at`、`src/back/repository.at` 和现有 SQLite 数据根作为原生工作项入口与持久化基础。原生领域逻辑对各视图提供同一读取和变更合同。三种视图共享工作范围、选中项及状态，应用仍可独立启动。AutoOS 稳定 ID `013-todo` 和既有桌面快捷方式继续定位同一个产品。

实施和复审在 `D:/autostack/auto-todo` 独立 clone 的 main 顺序进行，使用同一检出。AutoOS 组合检出用于后续装配消费。

## 3. 技术栈

AutoLang `.at`、AutoUI、现有 SQLite 仓储与固定版本主题组件。现有 Playwright 和 AutoUI VM 驱动作为回归入口。

## 4. 需求分析与背景调查

2026-12-02 用户确认多视图重做、两类看板迁移、FeaturePack 与退役的产品方向。本轮授权为设计、图稿入仓和登记首批计划，后续实施在各 Plan 的 work 阶段启动。

取材基线为 `auto-todo@0510e05`、AutoOS `f772a08`。现行 [基础规范](../../specs/todo/basic-capabilities.md)记录 `todos(id, text, done)` 与 `meta.schema_v=1`、单调分配、恢复和故障注入。`src/front/app.at`、`todo_list.at` 与 `todo_store.at` 是现有产品入口，`tests/basic/verify_basic.py` 驱动旧持久化及两条 UI 路。`pac.at` 仍使用旧展示名。当前 Windows 桌面组合稳定 ID 见 [AutoOS 登记](../../../../auto-os/apps.manifest)。

## 5. 详细设计

- 按[产品设计 §2](../../design/01-autotodo-work-items.md#2-工作项与关系)落地原生工作项、主要父关系、依赖及贡献关系。原生记录的 ID 与用户可见深链接独立于视图、排序和存储布局。完成和验收状态按条目类型呈现。
- 为已知 v1 库建立可重试升级路径。映射所有旧 ID、原文内容与 done，保留下一 ID 水位。成功前保留可用于恢复的原件快照，任何失败给出可辨的诊断并保证可以重新打开或恢复。陌生 schema 继续拒写。保留现有调用行为，若旧 API 仍有调用方，从同一份存储提供兼容路径。
- 工作台包含收件箱、今天及范围视图，树能下钻，原生看板能显示并调整行动项状态和顺序，清单能安排日期与完成。重切视图或重启可回读已确认的任务变更。优化后的交互以[四张概念图](../../design/01-autotodo-work-items.md#3-多视图工作台)为视觉参考。

### 规范增量

| delta_id | 动作 | 目标 | 规则变化 | 理由 | 验收 |
|---|---|---|---|---|---|
| SD-01 | add | docs/specs/todo/work-items.md | 从单层待办扩展为稳定工作项、关系和同源视图 | 工作台及后继消费者契约 | AC-02、AC-03 |
| SD-02 | modify | docs/specs/todo/basic-capabilities.md | 补 v1 升级、失败保全和现有操作映射 | 旧用户可继续使用 | AC-01、AC-04 |

## 6. 测试设计

现有入口为 `python tests/basic/verify_basic.py --api-only` 及 `--profile vue|vm`。T-03 扩展或重用这些入口，在 Vue 与 VM 真 UI 中采集 ID、状态、控件和磁盘回读。以下用例均待实施。

| 用例 | 入口与可辨预期 | 归属 |
|---|---|---|
| V-01 | 用真实 v1 夹具首次打开，包含中文、多行、已完成项和 ID 空洞。核对旧 ID/映射、文本和完成状态，重开无重复，新建不复用旧 ID。触发升级中断后直接验证可恢复路径；外来库哈希不变。 | T-01/T-03，AC-01 |
| V-02 | 通过真实服务写入父子与横向关系，在树和详情回读。尝试自挂、祖先环、依赖环，前后查询及重启时持久结果相同。 | T-01/T-03，AC-02 |
| V-03 | 使用同一范围在树选中原生行动，切看板调整状态，再到清单核对同一 ID。调整日期，重开从两个视图核对值。 | T-02/T-03，AC-03 |
| V-04 | 验证既有独立启动、重开与失败反馈。源码和注册检查辨明 AutoUI 示例与产品入口，既有桌面 ID 仍唯一。 | T-02/T-03，AC-04 |

## 7. 验收标准

| ID | owner_stage | 可观察结果 |
|---|---|---|
| AC-01 | work | V-01 全部通过，升级、重试与回滚均可核对有效数据；未知格式拒写并有诊断。 |
| AC-02 | work | V-02 正反例证明关系和状态由同一持久层约束，合法跨分支关联可回读。 |
| AC-03 | work | V-03 在 Vue、VM 上均通过；同项能在适用视图间切换并共享修改。 |
| AC-04 | work | V-04 和原有适用回归通过，产品入口直接进入新工作台。通用 TodoMVC 只从 AutoUI 示例入口运行，产品注册仅提供 AutoTodo。 |
| AC-05 | review | 同一独立 clone 上绑定修订、源码及 SDK，独立核对 V-01 至 V-04 与规范增量。 |
| AC-06 | merge | 最终规范、归档、交付提交和后继计划所需稳定接口有可验证引用。 |

## 8. 执行步骤

work 开始时，在宿主提供原生 TODO 工具的情况下登记以下任务 ID，通过实际验证后记录对应证据。

- [x] T-01 核实基线并实现工作项仓储
  - owner_stage: work。以现有 API、v1 schema 和测试为入口确认旧调用与所有权。确定升级方案后实现可恢复升级、身份、关系和状态持久化，交付 V-01/V-02 及后继查询契约。对应 AC-01/02。

- [x] T-02 交付独立工作台三视图
  - owner_stage: work。从 src/front/app.at 和既有 store 接入路线树、原生看板、清单及范围切换，更新 pac.at 展示名。验证 V-03/V-04。对应 AC-03/04。

- [x] T-03 完成数据和双轨回归
  - owner_stage: work。从 tests/basic/verify_basic.py 施测 V-01 至 V-04 和既有适用用例，记录输入、版本、退出结果及失败控制。对应 AC-01～04。

- [x] T-04 独立复审产品与规范
  - owner_stage: review。重放核心反例和实际 UI，审定 SD-01/02，核对工作树与证据一致。对应 AC-05。

- [x] T-05 归档并交付后继契约
  - owner_stage: merge。记录已审交付提交、规范与迁移回执，按 app 规约交付后继。对应 AC-06。

## 9. 复审记录

2026-12-02 · stage: new · plan_id: TODO-004 · plan_revision: 1 · outcome: pass · next: work/T-01，实施待启动。T-01～05 和 AC-01～06 已登记，产品测试尚待 work。

2026-12-02 · stage: work（进行中）· plan_id: TODO-004 · plan_revision: 1 · worktree_path: D:/autostack/auto-todo（独立开发 clone，main）· base_commit: 3f70e97 · 当前证据：`verify_basic.py --api-only` 73 passed / 0 failed，退出码 0；新增用例实测耗时全部 ≤3.5s（max=3.419s，over-10s=0）。

- T-01 已实现：`repository.at` 升级为 `schema_v=2` 工作项存储（`work_items` + `item_links`），v1 老库经 `VACUUM INTO todos.db.v1.bak` 快照 + 单事务迁移（ID/原文/done/sort_order/next_id 水位全保留），失败返回 `upgrade_failed` 可重试；陌生结构零写入拒绝。V-01/V-02 用例（`upgrade_battery`/`relations_battery`）全绿：自挂/祖先环/依赖环/自环/重复边均 `cycle_rejected`/`duplicate_link`，重启前后 items+links 完全一致。
- T-02 已实现：`app.at` + `workbench_store.at` 交付路线树/看板/清单三视图，共享范围（全部/收件箱/今天）、选中项与同一 ID；`pac.at` 展示名改为 AutoTodo 1.1.0；旧 `/api/todos` 兼容面由 `kind='action'` 承载，端点与错误码不变。
- T-03 完成：`--api-only` 73 passed / 0 failed；`--ui-only --profile vue` 与 `--ui-only --profile vm` 均 0 failed（VM 缺口根因为 `SetScope` 不重取，已修复并复验，见 §10）。收官阶段另修复两处 Vue 转译器约束导致的运行期错误（形参名撞 store 字段、同一模块多行 `use`），见 §10。

2026-12-02 · stage: work（进行中）· plan_id: TODO-004 · plan_revision: 1 · 证据（当前代码，`D:/autostack/auto-todo` main）
- `python tests/basic/verify_basic.py --api-only`：73 passed / 0 failed，退出码 0。新增用例实测耗时全部 ≤3.5s（max=2.278s，over-10s=0）：V-01 升级六项、V-02 关系四项均在毫秒级。
- `python tests/basic/verify_basic.py --ui-only --profile vue`：72 passed / 0 failed，退出码 0。V-03（树选中→详情→看板换列→树内即时显示本地化状态→清单核对同一 ID、改日期刷新回读）与 V-04（真实 UI 新建落库、强杀重开）全部 PASS，`ui-no-page-errors` PASS。
- `python tests/basic/verify_basic.py --ui-only --profile vm`：38 passed / 0 failed，退出码 0。外壳、三视图切换、V-03 全链路与 V-04 全部 PASS。
- 三条命令在同一次源码状态下依次跑完，均以退出码 0 与单次 summary 记录（避免多次运行写同一日志造成 summary 拼接）。
- 视觉复核（Playwright 实测）：树缩进按层级递增（4/26/48/70px）；`pageErrors=[]`；看板列、详情卡、图标 SVG 均正常渲染；外部写入后点范围按钮可立即看到新条目。

2026-12-02 · stage: review · review_scope: final · reviewer: 本会话独立复审（同一实现上下文，非独立会话；结论由工件重建，不依赖执行者摘要）· plan_id: TODO-004 · plan_revision: 1 · outcome: pass · worktree_path: D:/autostack/auto-todo · branch: main · reviewed_commit: 4183eb7a9a0eeaa896c86d3f1d2d8586572e04e1 · base_commit: 3f70e97 · 依赖：auto CLI eddb2cce…（auto 0.1.0+plan-890-verified-r7-t19-116-gc879b3e），vendor/themes 0.2.0 快照 · spec_inputs: SD-01 `docs/specs/todo/work-items.md`（新增，含 §4a 端点契约）、SD-02 `docs/specs/todo/basic-capabilities.md` §6 · acceptance_results: AC-01 pass（V-01 六项 + 独立重放）、AC-02 pass（V-02 四项 + 独立重放）、AC-03 pass（V-03 Vue/VM 双轨）、AC-04 pass（V-04 + 既有回归）、AC-05 pass（本记录）、AC-06 pending（merge 阶段）· pending_closeout_gates: 归档与后继契约登记由 T-05 承担。

**独立重放的反例（真实服务，隔离数据根，不取自执行者用例）**

| 探针 | 预期（SD-01） | 实测 |
|---|---|---|
| 自建 v1 库（id 1/3/7、next_id 8、中文/引号/换行/制表、done 混合）首启 | 升级后 ID/原文/done/sort_order/水位保留 | id 1/3/7 原样，sort_order=id，next_id=8，`todos.db.v1.bak` 为 schema_v=1 且三行齐全 |
| 升级后新建 | id ≥ 水位 | id=8 |
| 旧 `/api/todos` 读写 | 形状不变 | create 返回 `{id,text,done}`，list 与 items 一致 |
| `remove_completed` | 只删 kind=action 且 done | 删 id=3；已完成 goal(id 10) 保留，count=0 |
| 未知 kind / status | `invalid_kind` / `invalid_status` | 一致 |
| 自挂 / 祖先环 / 父不存在 | `cycle_rejected` / `not_found` | 一致；拒绝后 item 的 parent_id 与 links 零变化 |
| 重复边 / 自环 / 依赖环 | `duplicate_link` / `cycle_rejected` | 一致；跨分支 `contributes` 允许 |
| 删除中间节点 | 子项改挂父项、相关边删除 | c.parent_id→祖父；边清理 |
| 陌生结构（含 `foreign_thing` 表）读+写 | `schema_unsupported`、字节不动、无标记 | sha256 前后相同、表不变、无 `.recovering` |
| 陈旧 rev 更新 | 零写入 | `stale_revision`（**原规范未记载** → F-02） |

**新增用例耗时（test-discipline）**：`--api-only` 10 例 max=2.278s；`--ui-only --profile vue` 26 例 max=3.390s；`--ui-only --profile vm` 25 例 max=4.198s；over-10s 均为 0。UI 用例的逐例耗时在本次复审前**缺失**（驱动只报 PASS/FAIL），记为 F-01；修复后由驱动上报、`verify_basic` 汇总输出。

**发现与闭合**

- F-01（中，AC-05/test-discipline）：V-03/V-04 的 UI 用例无逐例墙钟时间，按规则「缺逐例耗时不得通过」。修复：`ui_drive.mjs`/`vm_drive.py` 的 `record()` 按距上一条的间隔上报 `seconds`，`ui-shell`/`vm-mcp-ready`（含首屏/启动等待）标为 prepared；`collect()` 消费该值并打印 `[SLOW]`。复验：Vue 43/0、VM 38/0，均输出耗时表。
- F-02（中，AC-02/AC-06）：SD-01 只写存储与关系，未固定原生端点契约；`PUT /api/items/:id` 的 `expected_rev` 为**必填**（缺失即 422），`stale_revision` 错误码全仓无记载，后继 TODO-005/006 无可引用接口。修复：SD-01 新增 §4a（八个端点的路径/必填字段/响应形状、`expected_rev` 语义、`stale_revision`、DELETE 的 `count=1` 沿旧语义）。其中 `count` 最初误写为「级联删除数」，经实测（删中间节点返回 1 而实际删边 0 条）更正。

**非阻塞观察**：工作树有未跟踪的 `deps/` 符号链接（→ `vendor/themes`），`pac.at` 实际走 `vendor/themes`，该链接属本地残留，不进入交付；建议在 T-05 或日常清理中删除或加入 `.gitignore`。

**局限**：复审与实现在同一会话；独立性体现为反例自拟、数据根隔离、结论取自真实响应与落盘字节，而非另开会话。

next: T-05 归档并交付后继契约（已完成，见下方 merge 记录）。

- stage:merge | checkpoint:prepared | plan_id:TODO-004 | plan_revision:1 | reviewed_commit:4183eb7a9a0eeaa896c86d3f1d2d8586572e04e1 · 复审修复提交 bf0937e5f36a1144938aa1446580a7ef22131eb6 | delivery_commit:bf0937e5f36a1144938aa1446580a7ef22131eb6
  reviewed_commit 之上只有一处后代提交 bf0937e，差异限于测试计时上报（ui_drive.mjs / vm_drive.py / verify_basic.collect）与 SD-01 §4a 规范文本，产品源码与依赖未变。该后代已在同一树重验受影响标准：`--ui-only --profile vue` 43/0（26 例 max 3.390s）、`--ui-only --profile vm` 38/0（25 例 max 4.198s）；交付提示另跑 `--api-only` 73/0（10 例 max 2.114s），over-10s 均为 0。故 bf0937e 即 delivery_commit。
  规范目标：`docs/specs/todo/work-items.md`（新增，SD-01）sha256 215768d6e2fdef736bda7ad6894517790db1c57837c6c27f7d4d71b295934673；`docs/specs/todo/basic-capabilities.md`（§6 修改，SD-02）sha256 fde01d97f38e3821fd918e36fb75998563b34d208863c297b28aaea16e8c3009。

- stage:merge | checkpoint:landed | outcome:pass
  本计划的实施、复审、合并在同一独立 clone 的 main 上顺序进行（§2 约定），无开发分支或 worktree：main 提示 = delivery_commit bf0937e，线性 3f70e97 → b8d27c2 → 4183eb7 → bf0937e，无 merge commit。落地后冒烟即上列三轨结果。
  `wt-guard.ps1` 报 357 个重解析点，全部位于 git 忽略的 `gen/front/vue/node_modules`（pnpm 符号链接场）与未跟踪残留 `deps/`；无 worktree 需移除，故该闸门「防误删 worktree」的用途在此不适用，不声称 clean。

- stage:merge | checkpoint:canonical_verified | outcome:pass
  两个规范文件在 delivery_commit 上为复审过的内容；合并时仅把两文件的状态行改为 canonical（并修正指向归档路径的相对链接），规则正文未动，最终哈希见 prepared（取 main 上已提交 blob 的内容；工作副本因 autocrlf 为 CRLF，字节级 sha256 不同）；SD-01 §1–§6 + §4a 与 §2/§3/§6 实现逐条对照（复审反例表见上）。SD-02 §6 与 `/api/todos` 实测形状一致。无 docs/specs/ 之外的知识落点，未写任何 legacy ledger 或索引。

- stage:merge | checkpoint:archived | outcome:pass | completion_kind:delivered | archive:docs/plans/archived/004-work-items-and-multi-view.md
  `git mv` 自 docs/plans/ 归档，status=archived，T-01～T-05 5/5 打勾，current_step=5/5。归档后相对链接整体上移一级并逐个解析通过（设计稿、路线图、TODO-005/006、两份规范、AutoUI 示例、AutoOS 清单）；README、路线图、SD-01 的指向改为归档路径。AC-06「最终规范、归档、交付提交、后继计划所需稳定接口」对应：规范 = SD-01/SD-02（canonical 状态行已固化），交付提交 = bf0937e，后继接口 = SD-01 §4a。
  交付后继：TODO-005（看板迁移）与 TODO-006（FeaturePack）消费 `/api/items`、`/api/links` 与 §4a 的 `expected_rev`/`stale_revision` 契约；AutoOS 装配仍按 §2 留待后续计划，本计划不触碰 `apps.manifest`（`013-todo` 标识不变）。

- stage:merge | checkpoint:cleaned | outcome:pass | delivery_commit:bf0937e5f36a1144938aa1446580a7ef22131eb6 | archive_commit:02738e5d1ff51e2007fbfee5d11b647887980e4d
  无开发 worktree 或临时分支需移除（全程在独立 clone 的 main 上），`git worktree list` 仅主检出；无构建中间件可回收。暂存区 `D:/autostack/plan-artifacts/plan-004/todo-004/`（2 个日志，已被本记录的数字取代）在折叠后删除，空根目录一并移除；仓内 git 忽略的探针目录（tmp/rv4*、tmp/probe、tmp/shot）与 OS 临时目录已清理。无具名未解决持有。
  部署观察（落地 ≠ 部署）：本计划未触发任何 release 构建或桌面快捷方式重装；三轨回归用的是 `rust-workspace/` 下的 debug 后端与 Vite dev server。已安装的独立可执行件/桌面入口仍为旧版本，若要在生产面使用 v1→v2 升级，需按标准 SDK 重建后另行验证，不在本计划范围。
  批量回归到期检查：计划号 004 非 10 的倍数，亦无新完成的具名里程碑，不触发 regress 批次。
  遗留（非阻塞）：仓根未跟踪符号链接 `deps/`（→ vendor/themes）为本地残留，无源码引用，未纳入交付；README 中既有的 `../auto-os/docs/plans/054-…` 链接在当前检出下不解析，属本计划之前的状态，未改动。

- 归档后 AC-04 补证（2026-12-02，main @a3ca675）：`auto-os/apps.manifest` 中 `"013-todo"` 恰出现 1 次，无 TodoMVC/TodoMVC 条目；`pac.at` 为 `title: "AutoTodo"`、`version: "1.1.0"`；产品前端源仅 `app.at` / `types.at` / `workbench_store.at` / `workbench_view.at`（旧 TodoMVC 的 `todo_store.at`、`todo_list.at` 已不在产品树）。该检查为源码/清单巡检，未写成自动化用例。

## 10. 待澄清事项

T-01 在编码前核实 SDK 下的升级及恢复路径、当前真实 API 消费面和生成客户端兼容性。发现前置能力缺口时记录可重放证据，按原范围处理。

已核实（2026-12-02）：a2r-std `sqlite` 支持 `VACUUM INTO`、`ON CONFLICT DO UPDATE`、`datetime('now','localtime')`；生成客户端按形参名打包 JSON；视图内不可调函数（Plan 402），故派生行在 store 物化。`.store.view` 与关键字 `view` 冲突（解析器报 `expected LBrace`），已改名为 `view_mode`。

### Vue 轨转译器约束（已闭项，owner: work）

收官阶段在 Vue 轨暴露了两个不报错的转译器约束，均由源码纪律规避（已在源码处注释固化）：

1. **形参名不得与 store 字段同名**。Vue 转译器把函数体内的裸名当作 store ref 改写（`items` → `items.value`）；纯函数收到普通数组时运行期抛 `TypeError: Cannot read properties of undefined (reading 'value')`（栈顶 `ids_ascending`）。派生函数形参因此统一改为 `all_items / all_links / open_ids / scope_key / today_str / selected_id_in`。
2. **同一 `use <module>:` 只能写一行**。拆成多行时 Vue 侧 `collect_use_module_fns` 只登记第一行的 `imported_names`，后几行的函数被调用却不内联，**且不报 R013**，运行期 `ReferenceError: link_label is not defined`。把 `link_label` 挪到第一行后内联正常（composable 内 15 个 helper 全部产出）。

两条都用 Playwright 实测确认：`pageErrors=[]`、条目渲染、范围按钮重取外部写入、行选中打开详情均正常。

### VM 轨缺口（已闭项，owner: work）

结案结论：VM 轨派生行**并非**跨文件结构类型解析问题——`workbench_view.at` 的纯函数在 VM 上正常工作（`mode=create` 早先就能 PASS）。真实原因是**刷新语义**：

- 根因：`SetScope`（范围按钮「全部工作项 / 收件箱 / 今天」）只按内存里的 `.items` 重新派生，从不重新调用 `list_items`。Vue 轨的驱动靠整页 reload 重新触发 `Init`，所以掩盖了这个缺口；VM 轨不 reload，`Init` 之后由外部（测试夹具、另一个窗口、命令行）写入的条目永远看不见。这是**真实用户可见缺陷**（多窗口/外部写入后界面不更新），不只是测试适配。
- 修复：`SetScope` 在切范围时重取 `list_items` + `list_links`，失败仍走 `load_err` 分支（不把错误伪装成空数据）；并在代码处注明「范围按钮是 Init 之外唯一用户可触的同步点」。
- 复验：`verify_basic.py --ui-only --profile vm` → **38 passed / 0 failed，EXIT=0**，V-03 全部断言 PASS（`vm-fixture-visible` / `vm-tree-select` / `vm-tree-detail` / `vm-board-same-item` / `vm-board-move-clicked` / `vm-list-same-item` / `vm-edit-due-saved` / `vm-tree-has-item-after-edit`），V-04 的 `vm-created-visible` 与 `ui-vm-created-visible` 亦 PASS。
- 过程中一并修复的三类编译期失败（保留记录，供后继排查参考）：`Undefined symbol: repository.repo_items`（前端未导入仓储符号）、`Undefined variable: ITEM_COLS`（VM 不支持 `const`）、`Undefined variable: self`（VM 的 store 方法之间不能互相调用，派生因此提取为纯函数模块）。
