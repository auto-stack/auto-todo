---
plan_id: TODO-006
status: archived
feature_name: Work Items Service 和嵌入式行动项面板
author: [Codex]
created_at: 2026-12-02
updated_at: 2026-12-04
plan_revision: 1
depends_on: ["TODO-005"]
current_step: 6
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
3. Vue 和 VM 都从真实入口验收；服务授权失败、版本拒绝和 Git 条目只读有独立负控。AutoOS 正式装配及旧入口退役由 [PLAN-092](../../../../auto-os/docs/plans/092-autotodo-assembly-and-kanban-retirement.md)承担。

## 2. 架构方案

产品代码和发布描述归 `D:/autostack/auto-todo` 独立 main，AutoNotes 消费接线归 `D:/autostack/auto-notes` 独立 main。本计划主改面在 AutoTodo，跨仓消费提交和版本绑定纳入同一交付记录；Notes 的 README 或落地 Spec 留指针。各仓实施与复审顺序共用同一独立检出。

服务保有原生工作项权限和写入，面板接收受信任宿主提供的调用上下文。Notes 保有文档、选区与引用解析权。独立 AutoTodo 和面板请求使用一致的工作项契约。

## 3. 技术栈

AutoLang `.at`、AutoUI 构建期组件、现有受管服务和授权，复用已交付的 SQLite 工作项仓储。按 [FeaturePack 契约](../../../../auto-os/docs/specs/communication/featurepack-v0.md)和 [按 App 授权先例](../../../../auto-os/docs/specs/communication/downloads-featurepack-hosting.md)取证。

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

- [x] T-01 验证组件与受管接线
  - owner_stage: work。用已交付 TODO-005、当前 FeaturePack 先例及 Notes 入口做有界探针，记录共享实例、端口、发布及授权方案，确认双轨可用路径。对应 AC-01～04。
  - 已冻结（2026-12-04，基于 `auto-todo@029f12a`、`auto-notes@c6a5694`）：服务接口 `work-items.fpack/1`（默认端口 `17815`，`GET /api/health` 返回 `{status:"ok",interface:"work-items.fpack/1",data_root}`）；策略文件 `TODO_FP_POLICY` → `<data_dir>/fp-policy.json`（UTF-8 无 BOM，按请求读取，缺席即 deny-all）；校验序 `interface_version` → `cred` → `operations` → `scopes`（精确匹配 `note:<id>`）→ `git:` 只读保护（`source_readonly`）；幂等表 `fp_receipts(principal,operation_id)` 与上下文表 `fp_item_refs(item_id,scope)` 增量合入 `schema_v = "2"`；UI 包 `workitemsfp 0.1.0`（`src/front/components/`，props/回调驱动）；AutoNotes 经 `dep workitemsfp { path: "../auto-todo/src/front/components" }` 与后端代理 `POST /api/fp/todo/*`（`013_TODO_DAEMON > WORK_ITEMS_DAEMON > 17815`，`WORK_ITEMS_FP_CRED`）消费。

- [x] T-02 发布服务契约与授权变更
  - owner_stage: work。已在 `src/back/work_items_fp.at`、`src/back/repository.at`、`src/back/api.at`、`src/back/db.at` 固化 `work-items.fpack/1` 契约、按请求 `fp-policy.json`（deny-all 默认）授权、`(principal, operation_id)` 幂等回执、`expected_rev` 冲突检测与 `git:` `source_readonly` 保护。

- [x] T-03 交付面板并接入 AutoNotes
  - owner_stage: work。已在 `src/front/components/` 发布 `workitemsfp 0.1.0`（`FpWorkItemsPanel` / `FpWorkItemRow`），在 `src/front/workbench_store.at` + `src/front/app.at` 落地「打开来源」回访；并在 `auto-notes@41cb5330c8c368f062241815f1152ae24483079d` 接入 `dep workitemsfp`、后端代理 `/api/fp/todo/*`（`http.post_bearer` 异步面 + 本机回环校验）及 `NotesStore` 草稿保留与幂等重试。

- [x] T-04 完成真实双宿主回归
  - owner_stage: work。已完成 `verify_work_items_featurepack.py`（API 10/0、Vue 11/0、VM 10/0）与受影响回归（`verify_basic.py --api-only` 73/0、`verify_kanban_migration.py --api-only` 15/0、`auto-notes` `verify_featurepack_service.py` 67/0），全部 `over-10s=0`；已起草 SD-01（`docs/specs/todo/work-items-featurepack.md`）与 SD-02（`auto-notes/docs/specs/notes/work-items-panel.md`）。

- [x] T-05 独立复审服务和面板
  - owner_stage: review。已绑定交付基线 `auto-todo@35104d4eb2d87c05b4ac19f91f3c7e4eaaf43c2e` 与 `auto-notes@41cb5330c8c368f062241815f1152ae24483079d` 在隔离临时目录重放 10/10 负控与边界用例（缺策略全拒绝、版本拒、坏凭据与越界拒、重放/载荷冲突/过时修订、`git:` 只读拒、非回环地址 `service_address_invalid`、断线 `service_unreachable`），并逐行核对 SD-01/SD-02 与 AC-01～05 一致。对应 AC-05。

- [x] T-06 交付固定版本给 AutoOS
  - owner_stage: merge。已将 SD-01（`docs/specs/todo/work-items-featurepack.md`）与 SD-02（`auto-notes/docs/specs/notes/work-items-panel.md`）升格 `canonical`，更新 `auto-notes/README.md`、`docs/roadmap-v0.6.md` 与 `README.md`，并归档本计划。对应 AC-06。

## 9. 复审记录

2026-12-02 · stage: new · plan_id: TODO-006 · plan_revision: 1 · outcome: pass · next: TODO-005 交付后 work/T-01，实施待启动。T-01～06 和 AC-01～06 已登记。

2026-12-04 · stage: work · plan_id: TODO-006 · plan_revision: 1 · outcome: pass · next: T-05 independent review
  - tools: `D:/autostack/auto-man/target/debug/auto.exe` (`auto 0.1.0+plan-890-verified-r7-t19-116-gc879b3e`, sha256 `eddb2cce50fd8afe08cd26959c2fe52e090eb833b5c8b9a3f27538b28d947fcf`), `D:/autostack/auto-ui/target/debug/auto-ui-tool.exe` (sha256 `1c7d9eef8f36359b9de6fce1e4b6c8227d27732c15c140d5b1ea09972562a1e1`)
  - consumer_commit: `auto-notes` `main` @ `41cb5330c8c368f062241815f1152ae24483079d`
  - verification:
    1. `python -u tests/basic/verify_work_items_featurepack.py --api-only`: **10 passed, 0 failed** (`measured=8, max=2.078s, over-10s=0`)
    2. `python -u tests/basic/verify_work_items_featurepack.py --ui-only --profile vue`: **11 passed, 0 failed** (`measured=8, max=1.980s, over-10s=0`)
    3. `cmd /c "python -u tests/basic/verify_work_items_featurepack.py --ui-only --profile vm < NUL"`: **10 passed, 0 failed** (`measured=7, max=4.037s, over-10s=0`)
    4. `python -u tests/basic/verify_basic.py --api-only`: **73 passed, 0 failed** (`measured=10, max=2.227s, over-10s=0`)
    5. `python -u tests/basic/verify_kanban_migration.py --api-only`: **15 passed, 0 failed** (`measured=14, max=0.141s, over-10s=0`)
    6. `auto-notes/tests/basic/verify_featurepack_service.py`: **PASS=67, FAIL=0, SKIP=0**
  - specs_drafted: `docs/specs/todo/work-items-featurepack.md` (SD-01, `proposed`), `auto-notes/docs/specs/notes/work-items-panel.md` (SD-02, `proposed`).

2026-12-04 · stage: review · review_scope: final · plan_id: TODO-006 · plan_revision: 1 · outcome: pass · next: T-06 canonical promotion and archive
  - limitation: single-session independent artifact replay (no separate reviewer session available).
  - baseline: `auto-todo` `main` @ `35104d4eb2d87c05b4ac19f91f3c7e4eaaf43c2e` + `auto-notes` `main` @ `41cb5330c8c368f062241815f1152ae24483079d` (clean committed code).
  - independent_replay: `review_t05_todo006.py` **10 passed, 0 failed** (`missing-policy-deny-all`, `wrong-version`, `bad-cred-and-scope`, `replay-conflict-stale`, `git-source-readonly`, `proxy-rejects-non-loopback`, `proxy-unreachable-when-down`).
  - spec_and_timing_audit: SD-01/SD-02 与源码实现一致；AC-01～05 全部满足；全量新增实测用例 `over-10s=0`。

2026-12-04 · stage: merge · plan_id: TODO-006 · plan_revision: 1 · outcome: pass · checkpoints: prepared, landed, canonical_verified, archived, cleaned
  - auto_todo_delivery_sha: `35104d4eb2d87c05b4ac19f91f3c7e4eaaf43c2e`
  - auto_todo_review_sha: `85c0a98d4aa971795b868b09d937010d62a54cd3`
  - auto_notes_delivery_sha: `41cb5330c8c368f062241815f1152ae24483079d`
  - auto_notes_canonical_sha: `bda3279dfde91a260bb62cc14986f3c85adc49e8`
  - deliverables: `workitemsfp 0.1.0`, `work-items.fpack/1`
  - canonical_specs:
    - `auto-todo/docs/specs/todo/work-items-featurepack.md` (`sha256: cf4bab4a856f8c5a682366f527f9d1ae835f1279004568a4b094088054ed5f19`)
    - `auto-notes/docs/specs/notes/work-items-panel.md` (`sha256: 391c415f959cde824e675aaaf7b034807b922f22c7c486418cc7294bfe4f7be0`)

## 10. 待澄清事项

T-01 核实稳定文档引用、两轨宿主打开路径以及既有 daemon 候选端口，确定与 Notes 自身服务并存的发布方案。
