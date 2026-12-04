# AutoTodo 产品路线图

更新于 2026-12-02。AutoTodo 将提供多层级工作项工作台、共享服务与嵌入面板。完整交互、数据边界和四张概念图见[产品设计](design/01-autotodo-work-items.md)。

## 当前基线

[TODO-001](plans/archived/001-durable-todos.md) 已交付待办 CRUD、稳定 ID、SQLite 持久化与恢复。[TODO-002](plans/archived/002-standalone-process-isolation.md) 已交付独立启动、进程隔离和 Vue/VM 回归。[TODO-003](plans/archived/003-current-sdk-cleanup-return-type.md) 已归档 SDK 兼容修正。已有数据与独立运行能力进入后继验收，实际行为以[现行规范](specs/todo/basic-capabilities.md)为准。

## 首批交付顺序

| 顺序 | 计划与交付 | 开始条件 | 完成条件 |
|---|---|---|---|
| 1 | [TODO-004](plans/archived/004-work-items-and-multi-view.md) · 工作项内核和多视图工作台 | 核实当前 SDK、旧数据与 AutoUI Demo 独立入口 | V1 用户库安全升级，树、清单、原生看板共享 ID 和持久状态，Vue/VM 双端通过。 |
| 2 | [TODO-005](plans/archived/005-kanban-board-migration.md) · 迁移手动板和 Git 只读计划板 | TODO-004 已交付稳定存储和视图契约 | 手动板字段与顺序对账、重试无重复；Git 板五态、进度、来源回访、只读与归档身份通过验收。 |
| 3 | [TODO-006](plans/archived/006-work-items-featurepack.md) · 跨 App 嵌入 | TODO-005 已交付，两种来源及权限边界可验证 | AutoNotes 和 AutoTodo 实际入口共用同一服务、工作项 ID 与可授权状态，双轨及拒绝用例通过。 |
| 4 | [AutoOS PLAN-092](../../auto-os/docs/plans/092-autotodo-assembly-and-kanban-retirement.md) · 系统托管、入口迁移与退役 | 三项产品计划已交付；独立仓提交可固定消费；PLAN-064 相关职责已对账 | 候选桌面安装验证单实例和两类板、旧入口指向新看板，验证可恢复后撤下独立 Kanban 注册。 |

四项初始状态均为 `drafting`。首批在 Windows 单用户本地环境验收，产品双端走 Vue/VM。Linux 发行接入跟随现有发行版准入进度，另行选择交付批次。

TodoMVC 作为 [AutoUI 教学示例](../../auto-ui/examples/ui/013-todo/README.md)独立演进。AutoTodo 在独立仓 main 上按顺序开发和复审，AutoOS 组合位按明确的交付版本更新。AutoKanban 的数据迁移、旧快捷方式迁移和应用注册清理由上述计划分别验收。
