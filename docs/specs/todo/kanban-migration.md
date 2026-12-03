# Spec：AutoKanban 手动板与 Git 计划板迁移（TODO-005 SD-01 草案）

状态：canonical（由 [TODO-005](../../plans/archived/005-kanban-board-migration.md) 交付与归档）。本规范补充 [work-items.md](work-items.md)，定义 AutoKanban 手动板一次性迁移、导入回执与 Git 只读计划板的接收规则与写保护边界。

## 1. 手动板迁移与幂等回执（AC-01）

- 配置与源文件解析顺序：
  - `boards.json`：`boards_path` 参数覆盖 → `AUTO_KANBAN_BOARDS` → `../auto-kanban/boards.json` → `D:/autostack/auto-kanban/boards.json`。
  - `manual.json`：`manual_path` 参数覆盖 → `AUTO_KANBAN_DATA` → `<boards_dir>/data/manual.json` → `../auto-kanban/data/manual.json` → `D:/autostack/auto-kanban/data/manual.json`。
- 生产导入入口：`POST /api/kanban/import-manual`，回执查询：`GET /api/kanban/receipts`。
- 导入原子性与校验：
  - 读取源文件后计算 `snapshot_sha256`；校验 `cards` 数组及每张卡的 `id`（非空且源内不重复）、`title`（非空）、`column ∈ {todo, doing, done}`、`priority ∈ {"", P0, P1, P2}`（空默认 `P2`）、`order`（整数）。任一校验失败直接返回 `invalid_source` / `duplicate_card_id`，零写入。
  - 按 `(column_weight, order, input_index)` 稳定排序，并在单事务 `BEGIN IMMEDIATE ... COMMIT` 内写入 `kanban_boards`、`work_items`（`kind='action'`、`board_id`、`priority`、`sort_order` 列内压紧 `0..n-1`、`source_ref="kanban:manual:<board_id>:<card_id>"`）、`kanban_card_map` 与 `kanban_imports` 回执。
  - 同快照重放（`snapshot_sha256` 一致）只读返回 `ok=true, replayed=true` 与既有映射，不重复建卡；源快照变化返回 `ok=false, err_code="snapshot_changed"` 与 `diff_json`（`added_ids` / `removed_ids` / `existing_ids`）。
  - 事务失败（含 `AUTO_TODO_FAULT=commit_fail`）完整回滚，零部分导入，原文件 SHA-256 不变。

## 2. 迁入手动板继续使用与同源身份（AC-02）

- 迁入工作项保留唯一整数 `id`，与「全部工作项」的路线树、清单视图共用同一 `work_items` 行（切换视图/范围保持同一 `#id`）。
- 看板专用写端点：
  - `POST /api/boards/:board_id/cards`
  - `PUT /api/boards/:board_id/cards/:cid`（支持 `title`、`detail`、`priority`、`expected_rev`）
  - `PUT /api/boards/:board_id/cards/:cid/move`
  - `DELETE /api/boards/:board_id/cards/:cid`
- 列内排序与删后压紧按 `board_id` 隔离，与全局工作项互不干扰。

## 3. Git 只读计划板与显式路线投影（AC-03）

- 根路径解析顺序：`env.get(root_env)`（若环境变量已设置但指向目录或 `docs/plans` 缺失，立即返回 `source_unavailable`，不静默回退）→ `../<repo>` → `D:/autostack/<repo>`。
- 扫描目录：`docs/plans`、`docs/plans/archive`、`docs/plans/archived`。
- 跨仓稳定键：`git:<repo_key>:<plan_id>`（缺 `plan_id` 时回退文件名 stem）。跨仓同号（如两仓同有 `PLAN-101`）与单仓归档移动（`docs/plans/` → `docs/plans/archive/`）保持 ID 稳定并更新 `rel_path`。
- 五态与归档结果：
  - `drafting` / `draft`（带 `parked` 徽章）/ `executing` / `execution_done` / `reviewed` / `archived`。
  - 归档结果区分 `delivered`（已交付）、`shelved`（已搁置）、`unknown`（历史结果未知，如无 frontmatter 的历史归档文件）。
- 显式结构投影与诊断：
  - 仅在源文档存在显式 `Phase` 标题、`T-NN` 任务锚点、`depends_on` 或 `roadmap_file` 表格锚点时投影节点与边。
  - 重复 `stable_id`（`duplicate_id`）、同文重复锚点（`anchor_conflict`）与缺失引用目标（`dangling_ref`）均记入 `diagnostics[]`，不静默覆盖。
- 原文回访：`POST /api/git-boards/source` 仅允许读取 `docs/` 下非逃逸路径，返回绝对路径、原文与行数。

## 4. 只读保护与失败区分（AC-04）

- 对任何 Git 板（`lang_plans`）或 `source_ref` 以 `"git:"` 开头的工作项，所有写端点（`POST/PUT/move/DELETE`）在业务执行前返回 `ok=false, err_code="source_readonly"`，源仓库文件零写入、哈希不变。
- `GET /api/git-boards/:board_id` 明确区分 `source_unavailable`（缺根/配置错误）与 `empty`（根存在且有效，但暂无 Plan 文档）。
