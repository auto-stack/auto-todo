# Spec：todo 工作项内核与多视图（TODO-004 SD-01 新增）

状态：canonical。TODO-004 SD-01 于 2026-12-02 交付并归档（[docs/plans/archived/004-work-items-and-multi-view.md](../../plans/archived/004-work-items-and-multi-view.md)）；
§4a 原生端点契约供 TODO-005/006 直接消费。现行
[basic-capabilities.md](basic-capabilities.md) 的 `/api/todos` 语义由 §5 兼容面
继续保证；本文只新增原生工作项能力与多视图共用身份规则。

## 1. 稳定工作项与身份（SD-01 / AC-01、AC-02）

- 存储为原生日志型工作项，字段固定：
  `id`（整数，单调分配）、`kind`、`title`、`status`、`parent_id`（0 = 无父项）、
  `due_date`（`YYYY-MM-DD` 或空）、`sort_order`（列内可见序）、`source_ref`、
  `notes`、`rev`（每次变更 +1）。
- `kind ∈ goal | roadmap | milestone | plan | phase | action`；未知 kind 拒写
  （`invalid_kind`）。
- `status ∈ todo | doing | review | done`，即看板四列；未知状态拒写
  （`invalid_status`）。
- `id` 与用户可见深链接独立于视图、排序与存储布局：切换视图、重排、重启后
  同一工作项保持同一 `id`（V-03）。删除最大 `id` 后不复用（沿 basic-capabilities §1
  单调分配器；水位存于 `meta.next_id`）。

## 2. 关系与约束（SD-01 / AC-02）

| 关系 | 语义 | 拒绝规则 |
|---|---|---|
| 主要父项 `parent_id` | 决定树中归属；每项至多一个 | 自挂（`parent_id == id`）、祖先环 → `cycle_rejected`；父项不存在 → `not_found` |
| 依赖 `depends` | 先后约束（有向：from 依赖 to） | 自环、原生依赖环 → `cycle_rejected`；重复边 → `duplicate_link` |
| 贡献 `contributes` | 横向关联到另一路线/目标 | 自环 → `cycle_rejected`；同一项可被多处引用（不设数量上限） |

- 环检测在写事务内完成，与写入同事务提交：拒绝时零写入，前后查询与重启后
  查询结果一致（V-02）。
- 删除工作项：子项改挂到被删项的父项（不留悬空父指针），其相关关系一并删除。
- 关系读取端点返回全量边，供树/详情回读（同一持久层，不另建视图状态）。

## 3. 多视图共用身份与选中（SD-01 / AC-03）

- 三个视图（路线树 / 看板 / 清单）读同一份工作项与关系集合，共享：
  - **范围**：`all`（全部）、`inbox`（无父的 `action`）、`today`（`due_date` 非空
    且 `<= today` 的未完成项）；范围切换不改变数据。
  - **选中项**：以 `id` 定位，切视图后保持；详情面板展示同一 `id` 的上级、状态、
    日期、依赖与贡献。
- 同一项在任一视图的变更（状态、日期、顺序、标题）由同一持久层写入，其他视图
  与重启后回读同一结果（V-03）。
- 「今天」由服务端在读取响应中给出（`today`），前端不持时钟、不在视图内计算。

## 4. 视图交互首批范围（SD-01 / AC-03、AC-04）

| 视图 | 首批交互 |
|---|---|
| 路线树 | 展开/收起层级、按父链缩进、查看子项计数、选中定位；可下钻编辑原生项 |
| 看板 | 四列（待开始/进行中/待复审/已交付）按 `status` 分组，列内顺序即 `sort_order`；换列与列内上移/下移持久化 |
| 清单 | 按「下一步 / 已完成」分组，显示上级、状态与安排日期；可在范围内新建行动项 |

- 视图切换与范围切换是纯前端状态，不触发重新分配 `id`、不复制条目。
- 失败（`load_err` / `action_err`）原样呈现 `err_code`，绝不假报成功；失败保留
  未提交的标题/日期输入，可重试。

## 4a. 原生端点契约（SD-01 / AC-02、AC-03）

后继看板迁移（TODO-005）与 FeaturePack（TODO-006）直接从这些端点消费，故在此固定。
所有响应为 JSON；失败仍返回 `ok=false` 与 `err_code`，不抛非 2xx 之外的自定义语义。

| 方法 | 路径 | 请求体字段（全部必填，除非注明） | 响应 |
|---|---|---|---|
| GET | `/api/items` | — | `ItemsResult{ok, err_code, err_detail, items[], today, next_id}` |
| POST | `/api/items` | `kind`, `title`, `parent_id`, `due_date`（`source_ref` 可省） | `ItemResult{ok, err_code, err_detail, item}` |
| PUT | `/api/items/:id` | `title`, `status`, `due_date`, `parent_id`, `expected_rev` | `ItemResult` |
| PUT | `/api/items/:id/move` | `status`, `order`（目标列内可见序号） | `ItemResult` |
| DELETE | `/api/items/:id` | — | `MutationResult{ok, err_code, err_detail, todo, count}`（成功时 `count=1`，沿 `/api/todos` 的既有语义） |
| GET | `/api/links` | — | `LinksResult{ok, err_code, err_detail, links[]}` |
| POST | `/api/links` | `from_id`, `to_id`, `kind ∈ depends|contributes` | `LinkResult{ok, err_code, err_detail, link}` |
| DELETE | `/api/links/:id` | — | `MutationResult` |

- **`expected_rev` 必填**（0 = 不做并发校验；> 0 时与当前 `rev` 比较）。
  版本不符返回 `stale_revision` 且零写入——这是乐观并发控制，不是错误重试。
  客户端拿到的 `item.rev` 即下次可用的期望值。
- 未知 `kind`/`status`/链接 `kind` 分别返回 `invalid_kind` / `invalid_status`；
  关系写入的完整错误码见 §2 上表。
- 删除返回的 `count` 沿用 `/api/todos` 的既有形状（成功 = 1），不表达级联数量；
  调用方若需确认级联结果，重新 `GET /api/items` 与 `GET /api/links`。

## 5. 与 `/api/todos` 的兼容面（SD-01 / AC-01、AC-04）

- `/api/todos` 全部端点路径、方法、请求形状与 `LoadResult`/`MutationResult`
  契约不变（见 [basic-capabilities.md](basic-capabilities.md) §3）。
- 其数据来源为同一存储中的 `kind='action'` 工作项；`done` 映射为
  `status == "done"`，`text` 映射为 `title`。旧调用方无需修改。
- `remove_completed` 只删除 `kind='action'` 且 `status='done'` 的项，不清除
  `goal/roadmap/milestone/plan/phase` 类型的已完成工作项。
- 既有错误码语义不变，新增 `upgrade_failed`（升级失败，可重试）。

## 6. v1 → v2 可恢复升级（SD-01 / AC-01）

- 打开门禁识别 `meta.schema_v == "1"` 时为旧库，执行一次性升级：
  1. `VACUUM INTO <数据根>/todos.db.v1.bak` 生成原件一致性快照，并 `quick_check`
     校验；快照失败即中止，主库不变。
  2. 单事务内建 v2 表、把 `todos(id, text, done)` 逐条映射为
     `work_items(kind='action', title=text, status=done?'done':'todo')`，
     `sort_order = id`（保住旧列表顺序），保留 `next_id` 水位，写
     `schema_v=2`，再 `DROP TABLE todos`，最后 `COMMIT`。
  3. 升级成功后立即刷新 `todos.db.bak` 一致性备份。
- 任一步失败回滚并返回 `upgrade_failed`：主库字节保持升级前状态，可重开重试；
  快照留在原处供恢复（不自动删除）。
- 所有旧 `id`、中文/引号/换行原文与完成状态原样保留；重开无重复，新建不复用
  旧 `id`（V-01）。
- 陌生结构继续拒写且零写入：`schema_v` 非 `1`/`2`、v2 缺表、或含白名单之外的
  用户表 → `schema_unsupported`，文件字节不动；损坏 → `corrupt`（沿
  basic-capabilities §3 的备份恢复契约）。

## 7. 工作台深化、关系编辑与入口偏好（TODO-007 SD-01）

> 状态：canonical（由 [TODO-007](../../plans/archived/007-workbench-depth-relations-and-handoff.md) 交付与归档；交付提交 `11f32d1`）。

- **「今天」范围**：`in_scope(it, "today", today)` 精确匹配 `status != "done" && due_date != "" && due_date <= today`。
- **搜索与多维筛选**：路线树 / 看板 / 清单三视图共享 `search_query`（ASCII 大小写不敏感匹配 `title` / `notes` / `source_ref`）与 `filter_mode ∈ {all, open, done, blocked, overdue}`；切视图不丢筛选与选中项，路线树在启用搜索或筛选时自动穿透折叠父节点展示匹配子项。
- **聚合进度与阻塞徽章**：含子项的工作项在三视图与详情面板展示 `done/total 已交付`；存在未完成 `depends` 目标的工作项展示 `阻塞` 徽章，前驱完成后实时消除。
- **详情与关系交互**：
  - `PUT /api/items/:id/details(id, notes, priority, expected_rev)` 更新原生工作项 `notes` 与 `priority ∈ {"", "P0", "P1", "P2"}`（非法返回 `invalid_priority`，版本冲突返回 `stale_revision`，`git:` 返回 `source_readonly`）。
  - `PUT /api/items/:id` 重设 `parent_id` 时在写事务内校验自身/祖先环（`cycle_rejected`）与父项存在性（`not_found`）。
  - 详情面板支持直接编辑 `notes`、`priority`、`parent_id` 并交互式增删 `depends` / `contributes` 关系。
- **初始视图偏好**：
  - `GET /api/preferences` 按 `AUTO_TODO_INITIAL_VIEW` 环境变量 → `<data_dir>/preferences.json` → 桌面存储 `AUTO_OS_DESKTOP_STORAGE` / `%APPDATA%/auto-os/desktop-storage.json` 的 `"todo.initial_view"` → 默认 `"tree"` 解析 `initial_view ∈ {tree, board, list}`。
  - `PUT /api/preferences(initial_view)` 校验并持久化到 `<data_dir>/preferences.json`（非法值返回 `invalid_view`）。工作台 `Init` 自动切入解析到的初始视图。
