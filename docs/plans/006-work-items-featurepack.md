---
plan_id: TODO-006
status: drafting
feature_name: Work Items Service 和嵌入式行动项面板
author: [Codex]
created_at: 2026-12-02
updated_at: 2026-12-02
plan_revision: 1
depends_on: ["TODO-005"]
current_step: 0
total_steps: 6
supersedes_spec_components: []
new_spec_components: [docs/specs/todo/work-items-featurepack.md]
touched_goals: []
affects: [src/back, src/front, auto-notes/src/front, tests/basic]
---

# TODO-006：Work Items Service 和嵌入式行动项面板

## 0. 变更摘要

将 AutoTodo 的工作项能力发布给受管调用方，并交付可嵌入的行动项面板。首个消费者为 AutoNotes，验证一条任务在两个应用中的实际回读。

## 1. 目标

1. 交付版本化、可独立查询的 Work Items Service 以及构建时绑定的面板组件。
2. AutoNotes 文档面板支持按上下文查看、创建或关联、切换完成和打开 AutoTodo。两边共用存储与 ID。
3. Vue 和 VM 都从真实入口验收；服务授权失败、版本拒绝和 Git 条目只读有独立负控。AutoOS 正式装配及旧入口退役由 [PLAN-092](../../../auto-os/docs/plans/092-autotodo-assembly-and-kanban-retirement.md)承担。

## 2. 架构方案

产品代码和发布描述归 `D:/autostack/auto-todo` 独立 main，AutoNotes 消费接线归 `D:/autostack/auto-notes` 独立 main。本计划主改面在 AutoTodo，跨仓消费提交和版本绑定纳入同一交付记录；Notes 的 README 或落地 Spec 留指针。各仓实施与复审顺序共用同一独立检出。

服务保有原生工作项权限和写入，面板接收受信任宿主提供的调用上下文。Notes 保有文档、选区与引用解析权。独立 AutoTodo 和面板请求使用一致的工作项契约。

## 3. 技术栈

AutoLang `.at`、AutoUI 构建期组件、现有受管服务和授权，复用已交付的 SQLite 工作项仓储。按 [FeaturePack 契约](../../../auto-os/docs/specs/communication/featurepack-v0.md)和 [按 App 授权先例](../../../auto-os/docs/specs/communication/downloads-featurepack-hosting.md)取证。

## 4. 需求分析与背景调查

2026-12-02 用户确认其他 App 使用嵌入面板，当前仅登记计划。取材基线 `auto-todo@0510e05`、`auto-notes@c6a5694`、AutoOS `f772a08`。Notes 既有编辑入口为 `src/front/app.at` 与 `editor.at`，已有构建时组件布局 `src/front/components/pac.at` 和 FeaturePack 规范。该先例支持发现、授权及组件交付，Notes 作为 Work Items 消费方的按钮、引用和实际代理接线由本计划验证。

## 5. 详细设计

- 能力 ID 为 `work-items`。拟用 `work-items.fpack/1` 版本和结构化就绪响应。T-01 核实可发布形式、健康探针、共享单实例和 Notes 的真实接线，确认接口字段、身份、端口分配和 Vue/VM 传输后冻结。
- 服务校验调用身份、操作和工作范围。首批消费面包含范围查询、创建、关联、设置完成及回访引用。请求重放要能回读同一提交，版本冲突保留最后一份已确认变更。越界读写和 Git 工作流状态写入均拒绝。
- AutoNotes 在用户显式打开的文档范围内展示面板。创建时使用经过授权的稳定文档引用，关联现有项需要目标可见。服务未就绪或写失败时保留草稿并给出可重试反馈。关闭面板后可继续使用原文档。
- 独立工作台和真实 AutoNotes 宿主共享数据根。该计划可以在隔离候选装配中证明托管链；正式发布、迁移 pin 和旧应用清理在 OS 计划处理。

### 规范增量

| delta_id | 动作 | 目标 | 规则变化 | 理由 | 验收 |
|---|---|---|---|---|---|
| SD-01 | add | docs/specs/todo/work-items-featurepack.md | 定义组件、服务版本、上下文、授权、重放及可回访身份 | 多 App 共用工作项 | AC-01～04 |
| SD-02 | add | auto-notes 的 docs/specs/notes/work-items-panel.md | 文档侧消费入口、授权边界与返回源文档 | 明确首个调用方合同 | AC-02～04 |

## 6. 测试设计

T-01 核实真实组件及受管调用链。T-02～04 增加候选端到端入口，现有验证范例见 AutoOS `scripts/tests/verify_featurepack_host.py` 和 Notes `tests/basic/verify_featurepack_editor.py`。下列用例待实施。

| 用例 | 输入、实际入口与预期 | 归属 |
|---|---|---|
| V-01 | 直接调用受管服务版本探针及范围查询，授权对象可见，未授权 App、同类型越界对象、版本不符和 Git 写入均拒绝，读取目标库与源文件无变更。 | T-02/T-04，AC-01 |
| V-02 | 从真实 Notes 文档打开面板，创建、关联、完成及回访。打开 AutoTodo 工作台核同一 ID、来源和完成状态；在工作台修改后返回面板再读。Vue、VM 分别验证。 | T-03/T-04，AC-02 |
| V-03 | 并行冷开两个独立宿主，观察同一实例与数据根；中断重试相同请求 ID 只提交一次，并发冲突及断线有可辨结果，重开回读已提交项。 | T-02/T-04，AC-03 |
| V-04 | 关闭面板后原 Notes 继续编辑；缺权限或失败保留未提交文字，重试显示真实结果。 | T-03/T-04，AC-04 |

## 7. 验收标准

| ID | owner_stage | 可观察结果 |
|---|---|---|
| AC-01 | work | V-01 通过，真实拒绝无越权读写，接口可无面板调用。 |
| AC-02 | work | V-02 两轨通过，ID、状态和回访源一致。 |
| AC-03 | work | V-03 在实际两个入口通过，实例、数据根与提交语义具名。 |
| AC-04 | work | V-04 两轨通过，保留 Notes 原始编辑体验及可重试反馈。 |
| AC-05 | review | 绑定产品、宿主和版本产物复验关键负控及 SD-01/02。 |
| AC-06 | merge | 两仓交付提交、组件及接口版本和回执可被 OS 固定消费，归档与跨仓引用正确。 |

## 8. 执行步骤

work 开始时，在宿主提供原生 TODO 工具的情况下登记以下任务 ID，通过实际验证后记录对应证据。

- [ ] T-01 验证组件与受管接线
  - owner_stage: work。用已交付 TODO-005、当前 FeaturePack 先例及 Notes 入口做有界探针，记录共享实例、端口、发布及授权方案，确认双轨可用路径。对应 AC-01～04。

- [ ] T-02 发布服务契约与授权变更
  - owner_stage: work。固化范围、版本、幂等和冲突处理，完成 V-01/V-03 所需服务及断线负控。对应 AC-01/03。

- [ ] T-03 交付面板并接入 AutoNotes
  - owner_stage: work。发布同版 AutoUI 组件，接入文档引用、行动项和打开 AutoTodo 的路径，验证 V-02/V-04。对应 AC-02/04。

- [ ] T-04 完成真实双宿主回归
  - owner_stage: work。执行四类用例以及 Notes 受影响回归，收集两轨、冷启动、失败和持久化证据。对应 AC-01～04。

- [ ] T-05 独立复审服务和面板
  - owner_stage: review。复核实际调用者身份、重放及服务就绪，与两仓修订和拟落地规范绑定。对应 AC-05。

- [ ] T-06 交付固定版本给 AutoOS
  - owner_stage: merge。在两独立仓交付规范和固定提交，校验可用版本和记录，归档主计划。对应 AC-06。

## 9. 复审记录

2026-12-02 · stage: new · plan_id: TODO-006 · plan_revision: 1 · outcome: pass · next: TODO-005 交付后 work/T-01，实施待启动。T-01～06 和 AC-01～06 已登记。

## 10. 待澄清事项

T-01 核实稳定文档引用、两轨宿主打开路径以及既有 daemon 候选端口，确定与 Notes 自身服务并存的发布方案。
