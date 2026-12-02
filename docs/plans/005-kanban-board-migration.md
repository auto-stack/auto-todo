---
plan_id: TODO-005
status: drafting
feature_name: 迁移 AutoKanban 手动板与 Git 计划板
author: [Codex]
created_at: 2026-12-02
updated_at: 2026-12-02
plan_revision: 1
depends_on: ["TODO-004"]
current_step: 0
total_steps: 6
supersedes_spec_components: []
new_spec_components: [docs/specs/todo/kanban-migration.md]
touched_goals: []
affects: [src/back, src/front, tests/basic]
---

# TODO-005：迁移 AutoKanban 手动板与 Git 计划板

## 0. 变更摘要

在 AutoTodo 工作台内接管 AutoKanban 两种板。手动板一次性导入到原生工作项，Git 计划板从原有配置连续读取。退役和旧入口切换由 [AutoOS PLAN-092](../../../auto-os/docs/plans/092-autotodo-assembly-and-kanban-retirement.md)完成。

## 1. 目标

1. 导入用户选定的手动板快照，完整恢复卡片字段、列与列内顺序，在 AutoTodo 继续使用。
2. Git 计划板保留原配置、状态和进度，能从卡片打开原文，并在统一模型内展示可可靠定位的路线、Plan 和任务关系。
3. 提供执行、失败、重试、对账和回退所需回执，由后续切换消费。

## 2. 架构方案

AutoTodo 工作项服务持有原生板及导入映射；Git 适配器产生带来源的只读工作项。配置信息用于注册可见视图和绑定源。主改面在 `D:/autostack/auto-todo` 独立 main；`D:/autostack/auto-kanban` 作为原实现与夹具来源。实施与独立复审顺序使用同一产品检出。

## 3. 技术栈

现有 AutoLang `.at`、SQLite 和双轨 UI 验证。以 AutoKanban 源、规范和夹具为语义参考，在 T-01 核实实际格式和可复用解析路径。

## 4. 需求分析与背景调查

2026-12-02 已批准设计和立项。取材基线 `auto-kanban@1efe9aa`、`auto-todo@0510e05`。读取 [旧看板规范](../../../auto-os/docs/specs/apps/kanban.md)、[注册配置](../../../auto-kanban/boards.json)、`src/back/boards_registry.at`、`manual_store.at`、`lang_plans.at` 和 tests 下的 manual、boards、fake-lang 夹具。旧手动板从 JSON 读取，旧计划板扫描活动和归档目录。旧手动数据路径可以由环境覆盖，默认相对旧运行目录；桌面装配需核对有效绝对源路径。

## 5. 详细设计

- 手动板迁移读取有效的 boards 配置和 manual 源文件，保存来源快照标识、板和卡片映射。校验后事务写入目标，映射包含源板与旧卡片 ID；按旧可见顺序落盘。重复同一快照返回同样的映射，源快照变化时明确提示差异并给出可对账的路径。已迁入工作项可以在新工作台继续修改。
- Git 板保留板 ID、标题、`root_env` 和原根解析顺序。支持实际档案布局 `archive/` 及 `archived/`，保持五态、步数与归档区可见性。稳定键使用仓库身份和 Plan 标识，处理旧文档的文件名后备定位。检测重复 ID 和不可用来源，显示可辨的诊断。明确归档结果与旧历史未知状态，保留真实原文路径。
- 为支持的显式路线条目、Phase、任务锚点与依赖关系投影，选一条实际 AutoOS 路线验证端到端下钻及导航。确认锚点冲突、悬空引用、归档路径迁移的行为。
- Git 对象在全部服务变更路径中为来源只读。工作台展示档案与工作流入口，原生行动项保有自己的可写身份。旧应用保留到 OS 侧切换完成。

### 规范增量

| delta_id | 动作 | 目标 | 规则变化 | 理由 | 验收 |
|---|---|---|---|---|---|
| SD-01 | add | docs/specs/todo/kanban-migration.md | 明确两类板接收规则、映射、回执和 Git 只读边界 | 切换可核对与恢复 | AC-01～04 |

## 6. 测试设计

T-02～04 将固定既有夹具与补充反例。旧板用 `node tests/run.mjs` 作为参考，实际测试参数在 T-01 核对。新工作台从 `python tests/basic/verify_basic.py` 或复用同一双轨驱动的新入口做真实 UI 和独立数据对账，用例均待实施。

| 用例 | 入口与可辨预期 | 归属 |
|---|---|---|
| V-01 | 用配置覆盖与含同列排序、P0/P2、多行文本的合法源运行真实导入，逐字段、逐序核对；同一快照重复导入只返回原映射。坏记录、重复 ID 和提交故障回滚，目标无部分导入，旧文件哈希不变。 | T-02/T-04，AC-01 |
| V-02 | Vue/VM 操作迁入的板，增改、换列、同列排序、删卡确认及重启恢复，核对列计数、顺序和服务结果。 | T-02/T-04，AC-02 |
| V-03 | 从配置打开 Git 板，核对活动与归档五态和步数。两仓用同号 Plan，归档移动前后核对 ID 与新路径；从真实路线下钻 Phase 和行动项，并打开依赖详情。 | T-03/T-04，AC-03 |
| V-04 | Git 板在真实 UI 展示只读，直接调用服务写入被拒且文件哈希不变。验证缺根和有效空板有不同结果，重复 ID 无静默覆盖，历史归档可见。 | T-03/T-04，AC-04 |

## 7. 验收标准

| ID | owner_stage | 可观察结果 |
|---|---|---|
| AC-01 | work | V-01 通过，交付逐项对账、可重试映射与源快照证明。 |
| AC-02 | work | V-02 在 Vue/VM 上通过，迁入板和原生多视图继续共享同一 ID。 |
| AC-03 | work | V-03 在两轨实际入口可读，并可回访原文。身份、来源、五态及进度的正确性有夹具和实际路线证据。 |
| AC-04 | work | V-04 通过，来源保护与失败语义可由服务和 UI 验证。 |
| AC-05 | review | 独立重放导入失败、重试和 Git 拒写，复审两轨证据、账项和 SD-01。 |
| AC-06 | merge | 规范、归档和交付提交绑定。映射及迁移回执交给 TODO-006、OS PLAN-092。 |

## 8. 执行步骤

work 开始时，在宿主提供原生 TODO 工具的情况下登记以下任务 ID，通过实际验证后记录对应证据。

- [ ] T-01 冻结旧板输入与对账口径
  - owner_stage: work。核 TODO-004 已交付提交、有效配置与旧真实入口。选择生产导入入口及合成夹具，记录支持格式、源根和快照策略。对应 AC-01～04。

- [ ] T-02 迁移手动板并验证继续使用
  - owner_stage: work。复用 manual_store 与旧板的已证行为，在 AutoTodo 实现 V-01/V-02。验收数据使用隔离副本。对应 AC-01/02。

- [ ] T-03 接入 Git 计划板与来源导航
  - owner_stage: work。从 lang_plans、boards_registry 及现有 Plan 元数据取证，完成只读投影、真实路线样本、导航和 V-03/V-04。对应 AC-03/04。

- [ ] T-04 完成双轨与迁移故障验证
  - owner_stage: work。运行 V-01～V-04 及受影响回归，交付快照、映射、对账和入口证据。对应 AC-01～04。

- [ ] T-05 独立复审两种板
  - owner_stage: review。绑定具体版本复跑关键反例，确认迁移回执可供系统切换使用。对应 AC-05。

- [ ] T-06 归档并向后继交付
  - owner_stage: merge。核实规范、交付源码及可取用的回执，记录版本和后继引用。对应 AC-06。

## 9. 复审记录

2026-12-02 · stage: new · plan_id: TODO-005 · plan_revision: 1 · outcome: pass · next: TODO-004 交付后 work/T-01，实施待启动。T-01～06 和 AC-01～06 已登记。

## 10. 待澄清事项

T-01 核真旧文件位置、卡片 ID 复用风险、适配器可直接复用的解析部分。T-03 在实际路线样本中锁定可稳定定位的文档结构和跨仓身份。
