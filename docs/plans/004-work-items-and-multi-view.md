---
plan_id: TODO-004
status: drafting
feature_name: 工作项内核与 AutoTodo 多视图重做
author: [Codex]
created_at: 2026-12-02
updated_at: 2026-12-02
plan_revision: 1
depends_on: []
current_step: 0
total_steps: 5
supersedes_spec_components: [docs/specs/todo/basic-capabilities.md]
new_spec_components: [docs/specs/todo/work-items.md]
touched_goals: []
affects: [src/back, src/front, pac.at, tests/basic]
---

# TODO-004：工作项内核与 AutoTodo 多视图重做

## 0. 变更摘要

将独立产品的 TodoMVC 外观升级为 AutoTodo 工作台，交付原生工作项存储与路线树、看板、清单。以[产品设计](../design/01-autotodo-work-items.md)和[路线图](../roadmap-v0.6.md)为目标。

## 1. 目标

1. 旧用户升级后能看到全部待办、完成状态和稳定身份，能够继续编辑或完成。
2. 同一范围内可切换路线树、原生看板和清单，并定位同一工作项。
3. TodoMVC 通用教学体验由 [AutoUI Demo](../../../auto-ui/examples/ui/013-todo/README.md)承载。首批以 Windows 本地 Vue/VM 双轨验收，后续工作由 [TODO-005](005-kanban-board-migration.md)、[TODO-006](006-work-items-featurepack.md)及 OS 装配计划分步承担。

## 2. 架构方案

`src/back/api.at`、`src/back/repository.at` 和现有 SQLite 数据根作为原生工作项入口与持久化基础。原生领域逻辑对各视图提供同一读取和变更合同。三种视图共享工作范围、选中项及状态，应用仍可独立启动。AutoOS 稳定 ID `013-todo` 和既有桌面快捷方式继续定位同一个产品。

实施和复审在 `D:/autostack/auto-todo` 独立 clone 的 main 顺序进行，使用同一检出。AutoOS 组合检出用于后续装配消费。

## 3. 技术栈

AutoLang `.at`、AutoUI、现有 SQLite 仓储与固定版本主题组件。现有 Playwright 和 AutoUI VM 驱动作为回归入口。

## 4. 需求分析与背景调查

2026-12-02 用户确认多视图重做、两类看板迁移、FeaturePack 与退役的产品方向。本轮授权为设计、图稿入仓和登记首批计划，后续实施在各 Plan 的 work 阶段启动。

取材基线为 `auto-todo@0510e05`、AutoOS `f772a08`。现行 [基础规范](../specs/todo/basic-capabilities.md)记录 `todos(id, text, done)` 与 `meta.schema_v=1`、单调分配、恢复和故障注入。`src/front/app.at`、`todo_list.at` 与 `todo_store.at` 是现有产品入口，`tests/basic/verify_basic.py` 驱动旧持久化及两条 UI 路。`pac.at` 仍使用旧展示名。当前 Windows 桌面组合稳定 ID 见 [AutoOS 登记](../../../auto-os/apps.manifest)。

## 5. 详细设计

- 按[产品设计 §2](../design/01-autotodo-work-items.md#2-工作项与关系)落地原生工作项、主要父关系、依赖及贡献关系。原生记录的 ID 与用户可见深链接独立于视图、排序和存储布局。完成和验收状态按条目类型呈现。
- 为已知 v1 库建立可重试升级路径。映射所有旧 ID、原文内容与 done，保留下一 ID 水位。成功前保留可用于恢复的原件快照，任何失败给出可辨的诊断并保证可以重新打开或恢复。陌生 schema 继续拒写。保留现有调用行为，若旧 API 仍有调用方，从同一份存储提供兼容路径。
- 工作台包含收件箱、今天及范围视图，树能下钻，原生看板能显示并调整行动项状态和顺序，清单能安排日期与完成。重切视图或重启可回读已确认的任务变更。优化后的交互以[四张概念图](../design/01-autotodo-work-items.md#3-多视图工作台)为视觉参考。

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

- [ ] T-01 核实基线并实现工作项仓储
  - owner_stage: work。以现有 API、v1 schema 和测试为入口确认旧调用与所有权。确定升级方案后实现可恢复升级、身份、关系和状态持久化，交付 V-01/V-02 及后继查询契约。对应 AC-01/02。

- [ ] T-02 交付独立工作台三视图
  - owner_stage: work。从 src/front/app.at 和既有 store 接入路线树、原生看板、清单及范围切换，更新 pac.at 展示名。验证 V-03/V-04。对应 AC-03/04。

- [ ] T-03 完成数据和双轨回归
  - owner_stage: work。从 tests/basic/verify_basic.py 施测 V-01 至 V-04 和既有适用用例，记录输入、版本、退出结果及失败控制。对应 AC-01～04。

- [ ] T-04 独立复审产品与规范
  - owner_stage: review。重放核心反例和实际 UI，审定 SD-01/02，核对工作树与证据一致。对应 AC-05。

- [ ] T-05 归档并交付后继契约
  - owner_stage: merge。记录已审交付提交、规范与迁移回执，按 app 规约交付后继。对应 AC-06。

## 9. 复审记录

2026-12-02 · stage: new · plan_id: TODO-004 · plan_revision: 1 · outcome: pass · next: work/T-01，实施待启动。T-01～05 和 AC-01～06 已登记，产品测试尚待 work。

## 10. 待澄清事项

T-01 在编码前核实 SDK 下的升级及恢复路径、当前真实 API 消费面和生成客户端兼容性。发现前置能力缺口时记录可重放证据，按原范围处理。
