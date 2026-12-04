# AutoTodo 第二阶段设计：工作台深化、日程重复与日历联动

> 状态：approved-design（2026-12-04，基于 [01-autotodo-work-items.md](01-autotodo-work-items.md) 与 Phase 1 四份 canonical 规范深化）。
> 现行基线：[work-items.md](../specs/todo/work-items.md) · [kanban-migration.md](../specs/todo/kanban-migration.md) · [work-items-featurepack.md](../specs/todo/work-items-featurepack.md) · [work-items-featurepack-hosting.md](../../../auto-os/docs/specs/communication/work-items-featurepack-hosting.md)。

## 1. 背景与阶段边界

Phase 1（`TODO-004` / `TODO-005` / `TODO-006` / `AutoOS PLAN-092`）已完成单写者 SQLite 工作项内核、树/看板/清单三视图工作台、手动板与只读 Git 计划板迁移、`work-items.fpack/1` 嵌入式服务（`auto-notes` 消费）以及独立看板退役。

Phase 2 围绕产品落地后的高频工作流补齐以下四块能力，**同时严格保持 `schema_v = "2"` 向后兼容与现有 `/api/items`、`/api/fp/v1/*` 契约不破坏**：

1. **工作台深化、关系编辑与入口偏好（`TODO-007`）**
   - 修正 `in_scope` 中 `"today_str"` 字面量误写导致「今天」范围无法正确过滤的缺陷。
   - 统一搜索（标题/备注/来源）与多维度过滤（`all | open | done | blocked | overdue`），跨路线树/看板/清单切换时保留筛选与当前选中项。
   - 父项聚合进度（`done/total 已交付`）与前驱依赖阻塞徽章（存在未完成 `depends` 目标时标记 `阻塞`）。
   - 详情面板交互式编辑：`notes`、`priority`（`P0|P1|P2|""`）、`parent_id` 重设上级（服务端 `BEGIN IMMEDIATE` 校验防环）以及 `depends` / `contributes` 关系的交互式增删。
   - 启动默认视图偏好 `GET/PUT /api/preferences`：按 `AUTO_TODO_INITIAL_VIEW` → `<data_dir>/preferences.json` → 桌面配置 `todo.initial_view`（承接 `PLAN-092` `LD-09` 写入的 `"board"`）→ `"tree"` 解析。

2. **日程安排、重复规则与近期视图（`TODO-008`）**
   - 在 `work_items` 增量增加 `recurrence`（`"" | daily | weekly | monthly`）与 `next_occurrence_id`（`INTEGER DEFAULT 0`），保持 `schema_v = "2"` 与既有数据无损自动升级。
   - 服务端墙钟日期引擎：严格校验 `YYYY-MM-DD`（含闰年与大小月），按月重复时对月末日期做目标月月末夹紧（如 `2026-01-31 → 2026-02-28`、`2024-01-31 → 2024-02-29`）。
   - **幂等原子滚转**：当带有效 `recurrence` 与 `due_date` 且 `next_occurrence_id == 0` 的工作项在单事务内转为 `done` 时，原子生成下一期 `todo` 工作项并回写 `next_occurrence_id`；后续即便重开再完成也不会重复生成。
   - 新增 `GET /api/items/scheduled?from_date=...&to_date=...`、`PUT /api/items/:id/schedule` 与 `POST /api/items/scheduled`，并在工作台新增「近期 7 天」（`upcoming`）范围与重复规则胶囊选择。

3. **`work-items.fpack/1` 日程扩展、`workitemsfp 0.2.0` 与 AutoCalendar 联动（`TODO-009`）**
   - 保持现有 6 个 `/api/fp/v1/*` 端点签名 100% 不变，增量新增 4 个受管端点：
     - `POST /api/fp/v1/query-schedule`（按 `[from_date, to_date]` 查询原生到期工作项）
     - `POST /api/fp/v1/schedule-create`（幂等创建带 `due_date` 与 `recurrence` 的行动项并写入 `fp_item_refs`）
     - `POST /api/fp/v1/reschedule`（幂等 + `expected_rev` 改期，拒 `git:` 只读项）
     - `POST /api/fp/v1/unlink`（幂等解除 `fp_item_refs` 绑定而不删除 `work_items` 本体）
   - `workitemsfp 0.2.0` 保留 `FpWorkItemsPanel`（确保 `auto-notes` 零回归），新增纯 props/回调驱动的 `FpScheduleTasksPanel`（Vue 与 VM 双端事件转发臂对齐）。
   - `auto-calendar`（`016-calendar`）通过 `workitemsfp 0.2.0` 与服务端 `#[api]` 代理（`http.post_bearer` 直调受管服务）在选中日下方展示/新建/完成/顺延 `+1天` 到期行动项；服务未就绪或未授权时 fail-closed 报错并保留「重试」，不影响日历本地事件 CRUD。

4. **AutoOS Phase 2 受管托管与组合装配（`AutoOS PLAN-094`）**
   - 重新构建发布 `work-items-service.exe`，扩展 `fp_provision_work_items_policy.{ps1,sh}` 为 `015-notes` 增授 `unlink`、为 `016-calendar`（`auto-calendar`）签发 `calendar:schedule` 范围凭据。
   - 更新 `apps.manifest` 中 `013-todo.daemon.host.consumer_credentials["016-calendar"]` 与托管规范，推进 `apps/auto-todo`、`apps/auto-calendar` 子模块提交并回归验收。

## 2. 兼容与安全红线

- **Axum `#[api]` 向后兼容**：`auto-lang` 生成的 Rust `Deserialize` 结构体不带 `#[serde(default)]`，因此 Phase 2 **绝不**向既有 `#[api]` 端点（`POST /api/items`、`PUT /api/items/:id`、`/api/fp/v1/{query,create,link,set-done,get,receipt}`）追加必填参数，统一以增量新端点或纯输出字段扩展承接。
- **失败显式与零越权**：`fp-policy.json` 按请求读取，缺失或非法时全部拒绝；`git:` 来源项在工作台改期/关联与 FeaturePack 调用中继续返回 `source_readonly`。
- **双端与性能门禁**：所有新增端到端用例在 Vue 与 VM（Iced）双轨实测，`stdin=DEVNULL`，单用例耗时不超过 `10s`（`over-10s=0`）。
