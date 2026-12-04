# 孩子成长记录应用 · 系统设计与任务分解（DESIGN）

> 文档版本：v1.0 ｜ 作者：架构设计 ｜ 日期：2026-12-02
> 依据：`docs/PRD.md`（v1.0，P0 共 24 条）＋ `docs/ARCHITECTURE.md`（v1.0）
> 性质：**施工图**。工程师据此一次性批量编码；P0 全量实现，P1/P2 仅预留接口/骨架、不实现。
> 配套：`docs/class-diagram.mermaid`（数据结构与类）、`docs/sequence-diagram.mermaid`（3 张关键时序图）。

---

## 1. 实现方案总览

本项目是"单机单库、以目录为核心资产"的轻量家庭应用，**不另起炉灶，完全沿用架构方案 v1.0 的技术选型**：后端 **Python + FastAPI**（单进程同时托管 API 与静态前端、自动生成 OpenAPI），数据层 **原生 sqlite3 + 薄 Repository 封装**（直控 PRAGMA / `.backup` / FTS5，不用 ORM），数据库 **SQLite 单文件 + WAL**（零运维、拷贝即迁移），前端 **React + Vite 构建为静态文件**（由 FastAPI 一并托管，部署只有一个应用容器），图表 **ECharts**（画 WHO 百分位参考带最省事），图片 **Pillow**（缩略图 + EXIF/GPS 处理），检索 **FTS5**（离线全文搜索），编排 **docker-compose 单文件 + 1 应用容器 + 1 备份容器**。

落地主线：Vite 构建产物在**多阶段 Dockerfile** 中拷入后端镜像的 `app/static/`，`uvicorn` 单进程对外；所有状态落在容器内 `/data`（宿主机绑定挂载 `D:\baby-growth\data`，**物理上位于任何双向同步区之外**）；`child_id` 从前端全局上下文注入、后端 Repository 层强制过滤，从第一天支持多孩；百科由人工导出的自包含 HTML 经一次性脚本切块建立 FTS5 索引，`current.html` 指针切换版本、运行时零在线 API；备份统一走 `sqlite3 .backup` + `integrity_check` + `manifest.sha256`，手动触发由 API 完成，定时/NAS 为 P1 预留骨架。分层严格遵循 Router → Service → Repository → Storage，边界清晰、可独立测试。

界面不引入 MUI/Tailwind 等重型 UI 框架，用原生 CSS + 少量组件，保持依赖最小、构建最快（架构方案未选 UI 库，避免无谓扩张）。

---

## 2. 完整文件清单

> 图例：`[P0]` 首版必做；`[预留]` P1/P2 只建骨架/接口、不实现业务。
> 容器内数据根一律 `/data`；宿主机路径仅出现在 `docker-compose.yml` 的卷映射中。

### 2.1 基础设施（Infrastructure）

| 相对路径 | 职责 |
|---|---|
| `docker-compose.yml` | 编排 `app` + `backup` 两容器；卷映射 `D:\baby-growth\data:/data`；端口 `127.0.0.1:8080:8080`（R-01/R-02/R-04/R-24） |
| `Dockerfile` | 多阶段构建：stage1 Node 构建前端 → stage2 Python 运行时拷入静态产物；创建 uid=1000 非 root 用户 |
| `.dockerignore` | 排除 `data/`、`node_modules/`、`.git/`、`__pycache__/` 等进入构建上下文 |
| `.env.example` | 环境变量样例：`TZ`、`DATA_ROOT=/data`、`APP_PORT`、`APP_PASSWORD`（空=关闭）、`BACKUP_CRON_ENABLED=false`、保留策略 |
| `requirements.txt` | Python 运行依赖（详见 §6） |
| `requirements-dev.txt` | 测试依赖 `[预留]`（pytest/httpx，供 QA 阶段） |
| `data/` | 运行时目录**模板**（真实数据落 `D:\baby-growth\data`）；含下列子目录的 `.gitkeep` |
| `data/db/.gitkeep` | 主库目录占位 |
| `data/photos/originals/.gitkeep` | 原图目录占位 |
| `data/photos/thumbs/.gitkeep` | 缩略图目录占位 |
| `data/photos/recycle/.gitkeep` | 回收站目录占位（软删除） |
| `data/encyclopedia/v/.gitkeep` | 百科历史版本目录占位 |
| `data/backups/db/daily/.gitkeep` | 日快照目录占位 |
| `data/backups/db/weekly/.gitkeep` | 周快照目录占位 |
| `data/backups/db/monthly/.gitkeep` | 月快照目录占位 |
| `data/backups/assets/.gitkeep` | 图片/百科打包目录占位 |
| `data/exports/.gitkeep` | 导出目录占位 `[预留]` |
| `seeds/who/who_reference.csv` | WHO P3/P50/P97 参考数据（按性别×月龄×指标，详见 §7.9） |
| `seeds/encyclopedia/tips.json` | 策展提示文本（生长/辅食/里程碑三处），与百科正文解耦（R-10/R-18/R-28） |

### 2.2 后端（app/）

**入口与配置**

| 相对路径 | 职责 |
|---|---|
| `app/__init__.py` | 包标识 |
| `app/main.py` | FastAPI 应用：注册各路由、挂载 `/media` 与 `/encyclopedia` 静态、全局异常/响应包装、启动初始化（R-03/R-22） |
| `app/config.py` | 所有路径常量与运行参数（§7.4），从环境变量读取 |
| `app/core/__init__.py` | 包标识 |
| `app/core/constants.py` | 免责声明文案、枚举、WHO 参数、保留策略、错误码（§7.1/7.2/7.6） |
| `app/core/dates.py` | 日期解析、月龄计算、**矫正月龄公式**（R-07） |
| `app/core/hashing.py` | 文件 sha256 流式计算（R-13） |
| `app/core/image.py` | Pillow：读 EXIF 拍摄时间、**剥离 GPS**、生成 WebP 缩略图、清除原图 GPS（R-14/R-15） |
| `app/core/who.py` | 从 `who_reference` 读取 P3/P50/P97 参考带（R-09） |

**数据层**

| 相对路径 | 职责 |
|---|---|
| `app/db/__init__.py` | 包标识 |
| `app/db/schema.sql` | **完整 DDL**（10 张表 + 索引 + FTS5 虚拟表 + schema_meta，详见 §3.1） |
| `app/db/connection.py` | 连接管理：PRAGMA 设置、`get_db()` 依赖、单写者 `threading.Lock` + `BEGIN IMMEDIATE` 事务上下文（§7.5） |
| `app/db/init_db.py` | 首次启动幂等初始化：执行 schema.sql、导入 WHO、写 `user_version`、建目录结构（R-24） |
| `app/db/migrations.py` | `user_version` 迁移框架（P0 仅 v1，预留升级钩子） |
| `app/repositories/__init__.py` | 包标识 |
| `app/repositories/base.py` | `BaseRepo`：通用 CRUD、事务边界、连接注入 |
| `app/repositories/children_repo.py` | children 表查询 |
| `app/repositories/growth_repo.py` | growth_records 查询（含按 child+日期范围） |
| `app/repositories/milestones_repo.py` | milestones + photo_links 关联查询 |
| `app/repositories/photos_repo.py` | photos + photo_links 查询（含回收站、去重命中） |
| `app/repositories/recipes_repo.py` | recipes + recipe_ingredients 查询、月龄筛选 |
| `app/repositories/encyclopedia_repo.py` | FTS5 MATCH 搜索、版本读写、切块批量写入 |

**服务层**

| 相对路径 | 职责 |
|---|---|
| `app/services/__init__.py` | 包标识 |
| `app/services/children_service.py` | 档案 CRUD + 派生月龄/矫正月龄（R-06/R-07） |
| `app/services/growth_service.py` | 生长记录 CRUD + 曲线数据组装（实测点 + WHO 参考带）（R-08/R-09） |
| `app/services/milestones_service.py` | 大事记 CRUD + **"新建+绑照片"原子事务** + 封面维护（R-11/R-12） |
| `app/services/photos_service.py` | 上传/sha256 去重/缩略图/GPS 剥离/软删除/回收站/归属修改（R-13~R-16） |
| `app/services/recipes_service.py` | 食谱 CRUD + 月龄筛选 + 详情提示拼装（R-17/R-18） |
| `app/services/encyclopedia_service.py` | 百科版本读取、搜索、内容读取、tips 读取、回滚编排（R-19~R-22） |
| `app/services/backup_service.py` | 手动快照：`.backup` + `integrity_check` + `manifest.sha256` + 状态（R-23/R-24） |

**路由层**

| 相对路径 | 职责 |
|---|---|
| `app/api/__init__.py` | 包标识 |
| `app/api/deps.py` | 公共依赖：解析/校验 `child_id`、可选口令鉴权、`get_db`、统一 `child_id` 过滤注入（R-04/R-05） |
| `app/api/errors.py` | 错误码常量 + 全局异常处理 + `{code,data,message}` 响应包装（§7.2） |
| `app/api/health.py` | `GET /healthz`：DB 连通性 + `integrity_check` 简检（R-03） |
| `app/api/children.py` | 儿童档案 5 个端点 |
| `app/api/growth.py` | 生长记录 + 曲线端点 |
| `app/api/milestones.py` | 大事记端点 |
| `app/api/photos.py` | 照片上传/浏览/删除/回收站/维护端点 |
| `app/api/recipes.py` | 食谱端点 |
| `app/api/encyclopedia.py` | 百科版本/搜索/内容/tips/导入/回滚端点 |
| `app/api/backup.py` | 快照状态/手动触发/列表端点 |

**数据模型（Pydantic schemas）**

| 相对路径 | 职责 |
|---|---|
| `app/schemas/__init__.py` | 包标识 |
| `app/schemas/common.py` | 统一响应模型、分页模型、错误响应模型 |
| `app/schemas/children.py` | 儿童档案入参/出参 |
| `app/schemas/growth.py` | 生长记录、曲线点、参考带模型 |
| `app/schemas/milestones.py` | 大事记入参/出参 |
| `app/schemas/photos.py` | 照片出参（**仅缩略图 URL，不含原图路径**） |
| `app/schemas/recipes.py` | 食谱/食材入参/出参 |
| `app/schemas/encyclopedia.py` | 版本、搜索命中、tips 模型 |

**脚本**

| 相对路径 | 职责 |
|---|---|
| `app/scripts/__init__.py` | 包标识 |
| `app/scripts/import_who_csv.py` | `who_reference.csv` → `who_reference` 表（幂等） |
| `app/scripts/import_encyclopedia.py` | **百科 HTML → FTS5 切块索引 + version.json + 指针切换**（R-19~R-21，详见 §7.10） |
| `app/scripts/snapshot_cli.py` | 调用 `BackupService.create_snapshot()` 的 CLI（手动 API 与备份容器共用同一逻辑） |
| `app/scripts/backup_daemon.py` | 备份容器入口：确保目录结构就位 + 定时循环骨架（`BACKUP_CRON_ENABLED=false` 时只驻留）（R-25 预留） |
| `app/scripts/maintenance.py` | 一键清除所有原图 GPS、回收站清理（R-15/维护动作） |
| `app/static/.gitkeep` | 前端构建产物挂载点占位（Vite outDir 指向此） |

### 2.3 前端（web/）

| 相对路径 | 职责 |
|---|---|
| `web/package.json` | 前端依赖与脚本（详见 §6） |
| `web/vite.config.ts` | `outDir=../app/static`；dev server `proxy /api→127.0.0.1:8080` |
| `web/tsconfig.json` | TS 编译配置 |
| `web/tsconfig.node.json` | Vite 配置 TS 环境 |
| `web/index.html` | HTML 入口 + 挂载点 |
| `web/src/main.tsx` | React 挂载入口 |
| `web/src/App.tsx` | 路由表 + 全局布局 + 儿童上下文 Provider + 免责声明常驻 |
| `web/src/types/index.ts` | 全部 TS 类型定义（对齐后端 schemas） |
| `web/src/api/client.ts` | fetch 封装：统一解包 `{code,data,message}`、错误码处理、口令 header |
| `web/src/api/endpoints.ts` | 各模块 API 调用函数 |
| `web/src/context/ChildContext.tsx` | 全局 `child_id` 状态、儿童列表加载、切换与 `localStorage` 持久化（R-05） |
| `web/src/hooks/useApi.ts` | 请求状态 hook（loading/error/data） |
| `web/src/components/layout/TopBar.tsx` | 顶部全局栏（应用名 + 切换器 + 设置入口） |
| `web/src/components/layout/ChildSwitcher.tsx` | 儿童切换器 + 档案编辑入口（R-05/R-06） |
| `web/src/components/common/Disclaimer.tsx` | 常驻免责声明条（R-22） |
| `web/src/components/common/TipCard.tsx` | 百科联动提示卡 + `current.html#anchor` 深链（R-10/R-18/R-28） |
| `web/src/components/common/Modal.tsx` | 通用弹窗 |
| `web/src/components/common/EmptyState.tsx` | 空状态占位 |
| `web/src/components/growth/GrowthChart.tsx` | ECharts 曲线：三条序列 + P3/P50/P97 参考带 + 矫正月龄 X 轴（R-09） |
| `web/src/pages/ChildrenPage.tsx` | 儿童档案列表/新建/编辑（R-06） |
| `web/src/pages/GrowthPage.tsx` | 成长曲线页：录入、指标切换、曲线、记录列表、解读卡（R-08/R-09/R-10） |
| `web/src/pages/MilestonesPage.tsx` | 大事记时间线：CRUD、筛选、绑照片/封面（R-11/R-12） |
| `web/src/pages/PhotosPage.tsx` | 相册：上传、缩略图浏览、筛选、详情/下载原图、回收站（R-13~R-16） |
| `web/src/pages/RecipesPage.tsx` | 食谱列表/详情、月龄筛选、食材过敏原、ch05 提示（R-17/R-18） |
| `web/src/pages/EncyclopediaPage.tsx` | 百科阅读：章节导航、`current.html` 内嵌、FTS 搜索高亮、版本显示（R-19~R-22） |
| `web/src/pages/SettingsPage.tsx` | 设置/备份：手动快照、校验状态、目录展示、百科导入/回滚、GPS 清除（R-21/R-23/R-24） |
| `web/src/styles/index.css` | 全局样式、布局、ECharts 容器 |

### 2.4 文档与测试（docs/ · tests/）

| 相对路径 | 职责 |
|---|---|
| `docs/PRD.md` | 已存在（产品经理产出） |
| `docs/DESIGN.md` | 本文（施工图） |
| `docs/class-diagram.mermaid` | 数据结构与类图（从 §3.2 提取） |
| `docs/sequence-diagram.mermaid` | 3 张关键时序图（从 §4 提取） |
| `tests/__init__.py` | 测试包标识 |
| `tests/conftest.py` | pytest fixtures：临时 DATA_ROOT、测试客户端、建库（供 QA） |
| `tests/test_health.py` | `/healthz` 测试（R-03） |
| `tests/test_children.py` | 档案 CRUD + 矫正月龄公式测试（R-06/R-07） |
| `tests/test_growth.py` | 生长记录唯一约束 + 曲线组装测试（R-08/R-09） |
| `tests/test_photos.py` | sha256 去重、缩略图、GPS 剥离、软删除测试（R-13~R-16） |
| `tests/test_milestones.py` | 大事记 + 原子绑照片测试（R-11/R-12） |
| `tests/test_recipes.py` | 食谱 CRUD + 月龄筛选测试（R-17/R-18） |
| `tests/test_encyclopedia.py` | FTS 搜索"辅食"命中 ch05、版本回滚测试（R-20/R-21） |
| `tests/test_backup.py` | 快照一致性 + integrity + manifest 测试（R-23/R-24） |

### 2.5 P0 需求 → 落点映射（覆盖校验）

| 需求 | 主要落点 |
|---|---|
| R-01 数据目录与隔离 | `docker-compose.yml`, `.env.example`, `app/config.py`, `data/` |
| R-02 容器编排 | `docker-compose.yml`, `Dockerfile` |
| R-03 健康检查 | `app/api/health.py`, `app/main.py` |
| R-04 内网绑定与口令 | `docker-compose.yml`, `app/api/deps.py`, `app/config.py` |
| R-05 多孩上下文 | `web/src/context/ChildContext.tsx`, `app/api/deps.py`, 所有 repo |
| R-06 档案 CRUD | `app/api/children.py`, `children_service/repo`, `ChildrenPage.tsx` |
| R-07 矫正月龄 | `app/core/dates.py`, `children_service.py`, `growth_service.py` |
| R-08 生长录入 | `app/api/growth.py`, `growth_service/repo`, `GrowthPage.tsx` |
| R-09 WHO 曲线 | `who_reference.csv`, `app/core/who.py`, `GrowthChart.tsx`, `/api/growth/curve` |
| R-10 生长解读卡 | `tips.json`, `TipCard.tsx`, `GrowthPage.tsx` |
| R-11 大事记 CRUD | `app/api/milestones.py`, `milestones_service/repo`, `MilestonesPage.tsx` |
| R-12 大事记关联照片 | `photo_links` 表, `milestones_service.py`, `MilestonesPage.tsx` |
| R-13 上传去重 | `app/core/hashing.py`, `photos_service.py`, `PhotosPage.tsx` |
| R-14 缩略图 | `app/core/image.py`, `photos_service.py` |
| R-15 GPS 剥离 | `app/core/image.py`, `maintenance.py` |
| R-16 浏览与软删除 | `app/api/photos.py`, `photos_service.py`, `PhotosPage.tsx` |
| R-17 食谱 CRUD | `app/api/recipes.py`, `recipes_service/repo`, `RecipesPage.tsx` |
| R-18 月龄筛选与 ch05 | `recipes_service.py`, `tips.json`, `TipCard.tsx`, `RecipesPage.tsx` |
| R-19 百科 HTML 内嵌 | `EncyclopediaPage.tsx`, `app/api/encyclopedia.py` |
| R-20 FTS5 搜索 | `encyclopedia_repo.py`, `import_encyclopedia.py`, `EncyclopediaPage.tsx` |
| R-21 版本与回滚 | `import_encyclopedia.py`, `encyclopedia_versions`, `encyclopedia.py` |
| R-22 免责与版权 | `app/core/constants.py`, `Disclaimer.tsx`, `version.json` |
| R-23 手动快照 | `backup_service.py`, `app/api/backup.py`, `snapshot_cli.py`, `SettingsPage.tsx` |
| R-24 备份目录结构 | `data/` 模板, `init_db.py`, `backup_daemon.py`, `docker-compose.yml` |

---

## 3. 数据结构与接口

### 3.1 表结构（DDL 级，基于架构方案 §3 细化，不改设计）

```sql
-- ============ 儿童档案 ============
CREATE TABLE IF NOT EXISTS children (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    name              TEXT    NOT NULL,
    birth_date        TEXT    NOT NULL,                       -- ISO YYYY-MM-DD
    sex               TEXT    NOT NULL CHECK (sex IN ('M','F')),
    is_preterm        INTEGER NOT NULL DEFAULT 0 CHECK (is_preterm IN (0,1)),
    gestational_weeks INTEGER,                                -- 出生孕周，如 32（足月=40）
    due_date          TEXT,                                   -- 预产期 ISO YYYY-MM-DD（矫正月龄备选）
    created_at        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now')),
    updated_at        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now'))
);

-- ============ 生长记录（(child_id, measured_at) 唯一） ============
CREATE TABLE IF NOT EXISTS growth_records (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    child_id               INTEGER NOT NULL REFERENCES children(id) ON DELETE CASCADE,
    measured_at            TEXT    NOT NULL,                   -- ISO YYYY-MM-DD
    weight_kg              REAL    CHECK (weight_kg IS NULL OR weight_kg > 0),
    length_cm              REAL    CHECK (length_cm IS NULL OR length_cm > 0),
    head_circumference_cm  REAL    CHECK (head_circumference_cm IS NULL OR head_circumference_cm > 0),
    notes                  TEXT,
    created_at             TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now')),
    updated_at             TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now')),
    UNIQUE (child_id, measured_at)
);
CREATE INDEX IF NOT EXISTS idx_growth_child_measured ON growth_records(child_id, measured_at);

-- ============ 大事记 ============
CREATE TABLE IF NOT EXISTS milestones (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    child_id    INTEGER NOT NULL REFERENCES children(id) ON DELETE CASCADE,
    occurred_at TEXT    NOT NULL,                             -- ISO YYYY-MM-DD
    title       TEXT    NOT NULL,
    category    TEXT    NOT NULL DEFAULT '成长',              -- 里程碑/成长/其它
    description TEXT,                                         -- 富文本 HTML（前端渲染须 sanitize）
    created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now')),
    updated_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now'))
);
CREATE INDEX IF NOT EXISTS idx_milestone_child_occurred ON milestones(child_id, occurred_at DESC);

-- ============ 照片（软删除 + sha256 去重 + GPS 标记） ============
CREATE TABLE IF NOT EXISTS photos (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    child_id     INTEGER REFERENCES children(id) ON DELETE SET NULL,  -- 可空：合影/未归属
    file_path    TEXT    NOT NULL,                             -- 相对 /data/photos/：originals/YYYY/MM/<name>
    thumb_path   TEXT    NOT NULL,                             -- 相对 /data/photos/：thumbs/YYYY/MM/<name>.webp
    taken_at     TEXT,                                         -- EXIF 拍摄时间；缺失用上传时刻
    sha256       TEXT    NOT NULL UNIQUE,                      -- 去重唯一索引（R-13）
    gps_stripped INTEGER NOT NULL DEFAULT 1 CHECK (gps_stripped IN (0,1)),
    deleted_at   TEXT,                                         -- 软删除（R-16）
    created_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now'))
);
CREATE INDEX IF NOT EXISTS idx_photo_child_taken ON photos(child_id, taken_at DESC);
CREATE INDEX IF NOT EXISTS idx_photo_deleted     ON photos(deleted_at);

-- ============ 照片多态关联（entity_type + entity_id，无物理外键） ============
CREATE TABLE IF NOT EXISTS photo_links (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    photo_id    INTEGER NOT NULL REFERENCES photos(id) ON DELETE CASCADE,
    entity_type TEXT    NOT NULL CHECK (entity_type IN ('milestone','growth','recipe')),
    entity_id   INTEGER NOT NULL,
    is_cover    INTEGER NOT NULL DEFAULT 0 CHECK (is_cover IN (0,1)),  -- 每实体至多 1 个封面（service 保证）
    created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now'))
);
CREATE INDEX IF NOT EXISTS idx_plink_entity ON photo_links(entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_plink_photo  ON photo_links(photo_id);

-- ============ 食谱 ============
CREATE TABLE IF NOT EXISTS recipes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    title           TEXT    NOT NULL,
    min_age_months  INTEGER NOT NULL CHECK (min_age_months >= 0),
    max_age_months  INTEGER NOT NULL CHECK (max_age_months >= min_age_months),
    steps_json      TEXT    NOT NULL DEFAULT '[]',            -- JSON 数组字符串
    cover_photo_id  INTEGER REFERENCES photos(id) ON DELETE SET NULL,
    notes           TEXT,
    created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now')),
    updated_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now'))
);
CREATE INDEX IF NOT EXISTS idx_recipe_age ON recipes(min_age_months, max_age_months);

-- ============ 食材 ============
CREATE TABLE IF NOT EXISTS recipe_ingredients (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    recipe_id     INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    name          TEXT    NOT NULL,
    quantity      TEXT,
    allergen_flag INTEGER NOT NULL DEFAULT 0 CHECK (allergen_flag IN (0,1)),
    sort_order    INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_ingredient_recipe ON recipe_ingredients(recipe_id);

-- ============ WHO 参考带（P3/P50/P97，由 CSV seed） ============
CREATE TABLE IF NOT EXISTS who_reference (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    sex         TEXT    NOT NULL CHECK (sex IN ('M','F')),
    age_months  INTEGER NOT NULL CHECK (age_months BETWEEN 0 AND 24),
    indicator   TEXT    NOT NULL CHECK (indicator IN ('weight','length','head_circumference')),
    p3          REAL    NOT NULL,
    p50         REAL    NOT NULL,
    p97         REAL    NOT NULL,
    UNIQUE (sex, age_months, indicator)
);

-- ============ 百科版本 ============
CREATE TABLE IF NOT EXISTS encyclopedia_versions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    version       TEXT    NOT NULL UNIQUE,
    file_name     TEXT    NOT NULL,                            -- 相对 v/<version>/ 的文件名
    sha256        TEXT    NOT NULL,
    source_url    TEXT,                                        -- 版权来源
    chapter_count INTEGER NOT NULL DEFAULT 0,
    is_current    INTEGER NOT NULL DEFAULT 0 CHECK (is_current IN (0,1)),
    imported_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now'))
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_encyc_current
    ON encyclopedia_versions(is_current) WHERE is_current = 1;  -- 至多一个当前版本

-- ============ 百科 FTS5 全文索引（trigram 支持中文子串） ============
CREATE VIRTUAL TABLE IF NOT EXISTS encyclopedia_fts USING fts5(
    chapter,                                                    -- ch01..ch16 / glossary / decisions / quickref
    anchor,                                                     -- 锚点，供深链 current.html#anchor
    title,
    content,
    tokenize = 'trigram'                                        -- SQLite >= 3.34；回退 unicode61（见 §7.11）
);

-- ============ schema 元信息（迁移） ============
CREATE TABLE IF NOT EXISTS schema_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
-- 初始化：INSERT OR IGNORE INTO schema_meta(key,value) VALUES ('user_version','1');

-- 连接级 PRAGMA（每连接，见 §7.5）：
-- PRAGMA foreign_keys=ON; PRAGMA busy_timeout=5000;
-- 库级（一次性，持久化）：PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;
```

**设计要点**：派生字段（实际月龄、矫正月龄）**不落库**，读时由 Service 计算；所有业务表带 `child_id` 或经 `photo_links` 归属孩子；`photos.sha256` 唯一约束即去重索引；`uq_encyc_current` 部分唯一索引保证单当前版本；FTS5 采用 trigram 以便中文"辅食"等子串命中。

### 3.2 数据结构与类图

```mermaid
classDiagram
    direction LR

    class Child {
        +int id
        +str name
        +str birth_date
        +str sex
        +bool is_preterm
        +int gestational_weeks
        +str due_date
    }
    class GrowthRecord {
        +int id
        +int child_id
        +str measured_at
        +float weight_kg
        +float length_cm
        +float head_circumference_cm
        +str notes
        +float corrected_age_months "derived"
    }
    class Milestone {
        +int id
        +int child_id
        +str occurred_at
        +str title
        +str category
        +str description
    }
    class Photo {
        +int id
        +int child_id
        +str file_path
        +str thumb_path
        +str taken_at
        +str sha256
        +bool gps_stripped
        +str deleted_at
    }
    class PhotoLink {
        +int id
        +int photo_id
        +str entity_type
        +int entity_id
        +bool is_cover
    }
    class Recipe {
        +int id
        +str title
        +int min_age_months
        +int max_age_months
        +str steps_json
        +int cover_photo_id
    }
    class RecipeIngredient {
        +int id
        +int recipe_id
        +str name
        +str quantity
        +bool allergen_flag
    }
    class EncyclopediaVersion {
        +int id
        +str version
        +str sha256
        +int chapter_count
        +bool is_current
    }
    class WhoReference {
        +int id
        +str sex
        +int age_months
        +str indicator
        +float p3
        +float p50
        +float p97
    }

    Child "1" --> "*" GrowthRecord : 拥有
    Child "1" --> "*" Milestone : 拥有
    Child "1" --> "*" Photo : 归属(可空)
    Recipe "1" --> "*" RecipeIngredient : 包含
    Photo "1" --> "*" PhotoLink : 被关联
    Milestone "1" --> "*" PhotoLink : 封面/配图
    Recipe "1" --> "*" PhotoLink : 配图

    class BaseRepo {
        +Connection conn
        +find_by(table, id) dict
        +insert(table, data) int
        +update(table, id, data) int
        +transaction() ContextManager
    }
    class ChildService {
        +get(id) Child
        +create(dto) Child
        +corrected_age_months(child, at) float
    }
    class GrowthService {
        +list(child_id, range) GrowthRecord[]
        +upsert(dto) GrowthRecord
        +curve(child_id, metric) CurveData
    }
    class MilestoneService {
        +create_with_photos(dto) Milestone
        +list(child_id) Milestone[]
    }
    class PhotoService {
        +upload(file, child_id) tuple
        +soft_delete(id) bool
        +purge_all_gps() int
    }
    class RecipeService {
        +create(dto) Recipe
        +list_by_age(age) Recipe[]
    }
    class EncyclopediaService {
        +search(q) Hit[]
        +current_version() Version
        +rollback() Version
    }
    class BackupService {
        +create_snapshot() Snapshot
        +status() dict
    }

    ChildService ..> BaseRepo : 使用
    GrowthService ..> BaseRepo : 使用
    GrowthService ..> ChildService : 矫正月龄
    MilestoneService ..> BaseRepo : 原子事务
    PhotoService ..> BaseRepo : 使用
    RecipeService ..> BaseRepo : 使用
    EncyclopediaService ..> BaseRepo : FTS 查询
    BackupService ..> BaseRepo : integrity_check
```

### 3.3 API 接口清单

> 约定：除 `/healthz` 与静态资源外，所有 `/api/*` 走可选口令鉴权（`X-App-Password`）。
> 统一响应体 `{code, data, message}`（§7.2）。`child_id` 作为 query（GET）或 body（POST/PUT）显式传入（§7.3）。

**健康检查**

| 方法 | 路径 | 请求要点 | 响应要点 |
|---|---|---|---|
| GET | `/healthz` | 无 | `{code:0,data:{status:"ok",db:true,integrity:"ok"},message:"ok"}`；DB 不可用 → HTTP 503 + `code:50001` |

**儿童档案**（R-06/R-07）

| 方法 | 路径 | 请求要点 | 响应要点 |
|---|---|---|---|
| GET | `/api/children` | 无 | `data: Child[]`（含派生 `age_months`, `corrected_age_months`） |
| POST | `/api/children` | `{name,birth_date,sex,is_preterm,gestational_weeks?,due_date?}` | `data: Child`，201 |
| GET | `/api/children/{id}` | 路径 id | `data: Child` |
| PUT | `/api/children/{id}` | 同 POST（可部分） | `data: Child` |
| DELETE | `/api/children/{id}` | 路径 id | `data:{deleted:true}`（级联删记录，照片 child_id 置空） |

**生长记录与曲线**（R-08/R-09）

| 方法 | 路径 | 请求要点 | 响应要点 |
|---|---|---|---|
| GET | `/api/growth/records` | `child_id, from?, to?` | `data: GrowthRecord[]`（含 `corrected_age_months`） |
| POST | `/api/growth/records` | `{child_id,measured_at,weight_kg?,length_cm?,head_circumference_cm?,notes?}` | `data: GrowthRecord`；`(child_id,measured_at)` 冲突 → `40901` |
| PUT | `/api/growth/records/{id}` | 同上（可部分） | `data: GrowthRecord` |
| DELETE | `/api/growth/records/{id}` | 路径 id | `data:{deleted:true}` |
| GET | `/api/growth/curve` | `child_id, metric=weight\|length\|head` | `data:{points:[{measured_at,age_months_corrected,value}], reference:[{age_months,p3,p50,p97}], sex, cutoff_months:24}` |

**大事记**（R-11/R-12）

| 方法 | 路径 | 请求要点 | 响应要点 |
|---|---|---|---|
| GET | `/api/milestones` | `child_id, category?, from?, to?` | `data: Milestone[]`（含 `cover_photo_id`, `photo_ids`），`occurred_at` 倒序 |
| POST | `/api/milestones` | `{child_id,title,category,occurred_at,description?,photo_ids:[],cover_photo_id?}` | 原子事务写入 milestone + photo_links；`data: Milestone`，201 |
| GET | `/api/milestones/{id}` | 路径 id | `data: Milestone`（含关联 photos） |
| PUT | `/api/milestones/{id}` | 同 POST（可部分） | `data: Milestone`（同步 photo_links） |
| DELETE | `/api/milestones/{id}` | 路径 id | `data:{deleted:true}`（删 links，不删物理照片） |

**照片**（R-13~R-16）

| 方法 | 路径 | 请求要点 | 响应要点 |
|---|---|---|---|
| POST | `/api/photos/upload` | multipart：`file`, `child_id?` | sha256 命中则复用：`data:{photo,reused:true}`；否则 `data:{photo,reused:false}`，201 |
| GET | `/api/photos` | `child_id?, from?, to?, include_deleted=false` | `data: PhotoDto[]`（**仅 thumb_url，无原图路径**） |
| GET | `/api/photos/{id}` | 路径 id | `data: PhotoDto`（含 `links`） |
| GET | `/api/photos/{id}/original` | 路径 id | 原图 `FileResponse`（仅详情/下载显式调用） |
| PUT | `/api/photos/{id}` | `{child_id?}` | 改归属；`data: PhotoDto` |
| DELETE | `/api/photos/{id}` | 路径 id | 软删除：`deleted_at` + 文件移入 `recycle/`；`data:{deleted:true}` |
| GET | `/api/photos/trash` | 无 | `data: PhotoDto[]`（deleted_at 非空） |
| POST | `/api/photos/{id}/restore` | 路径 id | 从回收站恢复；`data: PhotoDto` |
| POST | `/api/photos/purge-gps` | 无 | 全库原图清除 GPS；`data:{processed:N}` |

**食谱**（R-17/R-18）

| 方法 | 路径 | 请求要点 | 响应要点 |
|---|---|---|---|
| GET | `/api/recipes` | `child_id?（按当前月龄筛选）, min_age?, max_age?, ingredient?` | `data: Recipe[]`（含 ingredients） |
| POST | `/api/recipes` | `{title,min_age_months,max_age_months,steps:[],ingredients:[{name,quantity?,allergen_flag?}],cover_photo_id?,notes?}` | `data: Recipe`，201 |
| GET | `/api/recipes/{id}` | 路径 id | `data:{recipe, tips}`（tips 含 ch05 深链文案） |
| PUT | `/api/recipes/{id}` | 同 POST（可部分） | `data: Recipe` |
| DELETE | `/api/recipes/{id}` | 路径 id | `data:{deleted:true}` |

**百科**（R-19~R-22）

| 方法 | 路径 | 请求要点 | 响应要点 |
|---|---|---|---|
| GET | `/api/encyclopedia/version` | 无 | `data:{version,source_url,imported_at,sha256,chapter_count}` |
| GET | `/api/encyclopedia/search` | `q, limit=20` | `data:{hits:[{chapter,anchor,title,snippet}],total}` |
| GET | `/api/encyclopedia/content` | 无 | 返回 `current.html`（或由 `/encyclopedia/current.html` 静态服务） |
| GET | `/api/encyclopedia/tips` | 无 | `data: tips.json` 内容 |
| POST | `/api/encyclopedia/import` | `{html_path}`（人工导出文件，位于 `incoming/`）或 multipart file | 触发导入脚本；`data:{version,chapter_count,smoke_test}` |
| POST | `/api/encyclopedia/rollback` | 无 | 指针回退上一版本；`data:{version}` |

**备份**（R-23/R-24）

| 方法 | 路径 | 请求要点 | 响应要点 |
|---|---|---|---|
| GET | `/api/backup/status` | 无 | `data:{last_snapshot,last_integrity,manifest_ok,retention,dirs}` |
| POST | `/api/backup/snapshot` | 无（手动触发） | `data:{file,integrity:"ok",manifest_sha256,size_bytes}` |
| GET | `/api/backup/snapshots` | 无 | `data:[{type,file,date,size,integrity}]` |

---

## 4. 程序调用流程（时序图）

### 时序图 ①：生长记录录入并出曲线（R-07/R-08/R-09）

```mermaid
sequenceDiagram
    autonumber
    actor U as 家长
    participant P as GrowthPage.tsx
    participant A as growth_api
    participant D as deps(child_id/口令)
    participant S as GrowthService
    participant C as ChildService/dates
    participant R as GrowthRepo
    participant W as who.py / who_reference
    participant E as ECharts(GrowthChart)

    U->>P: 切换指标=体重，点"新增记录"
    P->>A: POST /api/growth/records {child_id,measured_at,weight_kg,...}
    A->>D: 校验口令 + child_id 合法
    D-->>A: ok
    A->>S: upsert(dto)
    S->>R: BEGIN IMMEDIATE; 查 (child_id,measured_at)
    alt 记录已存在
        R-->>S: 命中 → UPDATE
    else 新记录
        R-->>S: INSERT（唯一约束保证）
    end
    R-->>S: commit, 返回行
    S-->>A: GrowthRecord
    A-->>P: {code:0,data:record}
    U->>P: 曲线自动刷新
    P->>A: GET /api/growth/curve?child_id=&metric=weight
    A->>S: curve(child_id, metric)
    S->>C: 取 child.sex；对每条记录算矫正月龄<br/>矫正月龄=实际月龄-(40-孕周)/4.345（≤24月）
    C-->>S: points[含 age_months_corrected]
    S->>W: 按 sex+metric 取 age 0..24 的 P3/P50/P97
    W-->>S: reference[]
    S-->>A: CurveData{points,reference,cutoff_months:24}
    A-->>P: {code:0,data:CurveData}
    P->>E: setOption：三条实测序列 + P3/P50/P97 参考带，X=矫正月龄
    E-->>U: 曲线与参考带同屏渲染
```

### 时序图 ②：照片上传（sha256 去重 + 缩略图 + GPS 剥离）（R-13/R-14/R-15）

```mermaid
sequenceDiagram
    autonumber
    actor U as 家长
    participant P as PhotosPage.tsx
    participant A as photos_api
    participant S as PhotoService
    participant H as hashing.py
    participant R as PhotosRepo
    participant I as image.py(Pillow)
    participant F as 文件系统 /data/photos

    U->>P: 选择照片 + 归属孩子 + 上传
    P->>A: POST /api/photos/upload (multipart file, child_id)
    A->>S: upload(file, child_id)
    S->>H: sha256(file.stream) 流式计算
    H-->>S: digest
    S->>R: find_by_sha256(digest)
    alt 命中唯一索引（R-13）
        R-->>S: 已有 photo
        S-->>A: (photo, reused=true)
        A-->>P: {code:0,data:{photo,reused:true}}
        Note over S,P: 不落新文件、不新增记录
    else 未命中
        R-->>S: none
        S->>I: read_exif(file) → taken_at；strip_gps()；<br/>make_thumb(长边800, WebP q=80)
        I-->>S: taken_at, cleaned_image, thumb_bytes, gps_stripped=1
        S->>F: 写 originals/YYYY/MM/<YYYYMMDD_HHMMSS_sha8>.<ext><br/>写 thumbs/YYYY/MM/<name>.webp
        F-->>S: file_path, thumb_path
        S->>R: BEGIN IMMEDIATE; INSERT photos(sha256=digest,...)
        R-->>S: commit, photo
        S-->>A: (photo, reused=false)
        A-->>P: {code:0,data:{photo,reused:false}}
    end
    P->>A: GET /api/photos?child_id=... （列表）
    A->>S: list(...)
    S->>R: 查未删除记录
    R-->>S: rows
    S-->>A: PhotoDto[]（仅 thumb_url，对外不返回坐标/原图路径）
    A-->>P: 缩略图瀑布流渲染
```

### 时序图 ③：手动触发一致性快照（R-23/R-24）

```mermaid
sequenceDiagram
    autonumber
    actor U as 家长
    participant P as SettingsPage.tsx
    participant A as backup_api
    participant S as BackupService
    participant DB as growth.db (WAL)
    participant FS as 文件系统 /data/backups
    participant M as manifest.sha256

    U->>P: 设置页点"立即创建快照"
    P->>A: POST /api/backup/snapshot
    A->>S: create_snapshot()
    S->>FS: 确保 db/{daily,weekly,monthly} + assets/ 目录存在（R-24）
    FS-->>S: dirs ready
    S->>DB: sqlite3 .backup → backups/db/daily/YYYYMMDD.db<br/>（在线备份 API，自动合并 WAL，产出自包含单文件）
    DB-->>S: backup 完成，file 路径
    S->>DB: PRAGMA integrity_check（对新快照连接）
    alt integrity_check = ok
        DB-->>S: "ok"
        S->>FS: 计算快照 sha256，追加 manifest.sha256（含 db + 图片清单）
        FS-->>S: manifest 写入成功
        S->>S: 更新 last_snapshot / last_integrity 状态
        S-->>A: Snapshot{file,integrity:"ok",manifest_sha256,size_bytes}
        A-->>P: {code:0,data:Snapshot}
        P-->>U: 回显 ✓ integrity_check=ok / manifest ✓
    else integrity != ok
        DB-->>S: 错误信息
        S-->>A: 抛异常 → code:50001
        A-->>P: {code:50001,...}
        P-->>U: 显示"快照校验失败，未计入有效备份"
    end
    Note over S,FS: 禁止直接 cp 活动库或三件套；定时(日/周/月)与 NAS 推送为 P1（backup_daemon 预留）
```

---

## 5. 任务列表（核心产出 · 按依赖顺序）

> 分批组织：**M0 基础骨架 → M1 数据层 → M2 后端 API → M3 前端 → M4 备份与百科 → M5 集成**。
> 每个任务格式：`任务编号 / 涉及文件 / 依赖任务 / 验收标准`。工程师按批实现，前一批验收通过再进下一批。

### 批次 M0 — 基础骨架

**T01 · 项目基础设施与可运行骨架** `[P0]`
- **涉及文件**：`docker-compose.yml`, `Dockerfile`, `.dockerignore`, `.env.example`, `requirements.txt`, `requirements-dev.txt`, `web/package.json`, `web/vite.config.ts`, `web/tsconfig.json`, `web/tsconfig.node.json`, `web/index.html`, `app/__init__.py`, `app/main.py`（骨架）, `app/config.py`, `app/core/constants.py`, `app/api/errors.py`, `app/api/deps.py`（骨架）, `app/api/health.py`（骨架）, `app/static/.gitkeep`, `web/src/main.tsx`, `web/src/App.tsx`（骨架）
- **依赖任务**：无
- **验收标准**：干净机器执行 `docker compose up -d` 两容器启动；`curl http://127.0.0.1:8080/healthz` 返回 200（初始可先返回固定 ok）；镜像内进程为 uid=1000；`docker compose config` 校验卷映射为 `D:\baby-growth\data:/data`、端口为 `127.0.0.1:8080:8080`。

### 批次 M1 — 数据层

**T02 · 数据库、连接、迁移与数据模型** `[P0]`
- **涉及文件**：`app/db/schema.sql`, `app/db/connection.py`, `app/db/init_db.py`, `app/db/migrations.py`, `app/repositories/__init__.py`, `app/repositories/base.py`, `app/repositories/children_repo.py`, `app/repositories/growth_repo.py`, `app/repositories/milestones_repo.py`, `app/repositories/photos_repo.py`, `app/repositories/recipes_repo.py`, `app/repositories/encyclopedia_repo.py`, `app/core/dates.py`, `app/core/hashing.py`, `app/core/who.py`, `app/scripts/import_who_csv.py`, `seeds/who/who_reference.csv`, `app/schemas/*.py`（common/children/growth/milestones/photos/recipes/encyclopedia）, `web/src/types/index.ts`
- **依赖任务**：T01
- **验收标准**：启动后 `growth.db` 自动建表（10 表 + FTS5 虚拟表 + 索引 + `schema_meta.user_version=1`）；`PRAGMA journal_mode=WAL`、`foreign_keys=ON`、`busy_timeout=5000` 生效；`who_reference` 导入 150 行（2 性别×25 月龄×3 指标）；`data/backups/db/{daily,weekly,monthly}`、`data/photos/{originals,thumbs,recycle}` 等目录自动就位（R-24）；矫正月龄函数对 32 周早产儿样例输出符合 R-07 公式。

### 批次 M2 — 后端 API

**T03 · 五大业务模块 Service 与 API** `[P0]`
- **涉及文件**：`app/core/image.py`, `app/services/children_service.py`, `app/services/growth_service.py`, `app/services/milestones_service.py`, `app/services/photos_service.py`, `app/services/recipes_service.py`, `app/services/__init__.py`, `app/api/children.py`, `app/api/growth.py`, `app/api/milestones.py`, `app/api/photos.py`, `app/api/recipes.py`, `app/api/deps.py`（完善）, `app/api/health.py`（完善）
- **依赖任务**：T02
- **验收标准**：五大模块全部 CRUD 端点可用且遵循 `{code,data,message}`；`(child_id,measured_at)` 重复返回 40901；矫正月龄与 WHO 参考带随 `/api/growth/curve` 一并返回；"新建大事记+绑照片"为单事务（失败全回滚）；照片上传同文件二次上传 `reused=true` 且无新文件；缩略图为 WebP 长边≤800；新增照片 `gps_stripped=1` 且 API 不返回 GPS 坐标；软删除后列表不可见、文件在 `recycle/`；`/healthz` 真实反映 DB 连通与 integrity，DB 断开时返回 503。

### 批次 M3 — 前端

**T04 · 前端全局框架与五大业务页面** `[P0]`
- **涉及文件**：`web/src/api/client.ts`, `web/src/api/endpoints.ts`, `web/src/hooks/useApi.ts`, `web/src/context/ChildContext.tsx`, `web/src/components/layout/TopBar.tsx`, `web/src/components/layout/ChildSwitcher.tsx`, `web/src/components/common/Disclaimer.tsx`, `web/src/components/common/TipCard.tsx`, `web/src/components/common/Modal.tsx`, `web/src/components/common/EmptyState.tsx`, `web/src/components/growth/GrowthChart.tsx`, `web/src/pages/ChildrenPage.tsx`, `web/src/pages/GrowthPage.tsx`, `web/src/pages/MilestonesPage.tsx`, `web/src/pages/PhotosPage.tsx`, `web/src/pages/RecipesPage.tsx`, `web/src/styles/index.css`, `web/src/App.tsx`（整合路由）
- **依赖任务**：T02（types）、T03（API）
- **验收标准**：五大模块页面按 PRD §4 线框可交互；顶部切换 `child_id` 后曲线/大事记/相册/食谱立即重过滤；成长曲线 ECharts 叠加 P3/P50/P97 参考带、早产儿按矫正月龄定位（≥2 条记录同屏显示）；食谱详情顶部固定"满 6 月龄、富铁起步、单一引入观察 3~5 天"并深链 `current.html#ch05`；所有百科联动卡底部常驻免责声明；构建产物落入 `app/static/` 且被后端正确托管。

### 批次 M4 — 备份与百科

**T05 · 备份能力、百科导入/搜索与设置页** `[P0]`
- **涉及文件**：`app/services/backup_service.py`, `app/services/encyclopedia_service.py`, `app/api/backup.py`, `app/api/encyclopedia.py`, `app/schemas/__init__.py`（补充）, `app/scripts/import_encyclopedia.py`, `app/scripts/snapshot_cli.py`, `app/scripts/backup_daemon.py`, `app/scripts/maintenance.py`, `seeds/encyclopedia/tips.json`, `web/src/pages/SettingsPage.tsx`, `web/src/pages/EncyclopediaPage.tsx`
- **依赖任务**：T02、T03
- **验收标准**：点"立即创建快照"产出 `backups/db/daily/YYYYMMDD.db`，`integrity_check=ok` 才计入有效并写 `manifest.sha256`，三项产物可在设置页核对；百科导入脚本读入人工导出 HTML → 生成 `version.json` + 重建 FTS5 + 切 `current.html` 指针，搜索"辅食"命中 ch05 且能跳锚点；重复导入幂等、失败可回滚上一版本；百科页 16 章可读、断网可用、免责声明常驻；备份目录结构符合 R-24 命名。

### 批次 M5 — 集成与验收

**T06 · 全栈集成、初始化串联与需求逐条验收** `[P0]`
- **涉及文件**：`app/main.py`（最终整合：路由注册、静态挂载、异常包装、启动调用 `init_db.py` + `import_who_csv.py`）, `docs/sequence-diagram.mermaid`, `docs/class-diagram.mermaid`, `data/`（模板补齐）, `tests/*`（由 QA 阶段完善）
- **依赖任务**：T01、T02、T03、T04、T05（全部前置）
- **验收标准**：`docker compose up -d` 后 `/healthz` ok、前端首页可访问、无外网绑定；PRD P0 **24 条需求逐条通过**（按 §2.5 映射核对）；口令开启后未携带口令的 API 被拒绝、关闭时可访问；拷贝 `data/` 到新机 `up -d` 后数据一致（迁移冒烟）；工程无残留 TODO 阻塞 P0。

### 任务依赖图

```mermaid
graph LR
    T01["T01 (M0)<br/>基础设施骨架"] --> T02["T02 (M1)<br/>数据层"]
    T02 --> T03["T03 (M2)<br/>后端 API"]
    T02 --> T04["T04 (M3)<br/>前端"]
    T03 --> T04
    T02 --> T05["T05 (M4)<br/>备份与百科"]
    T03 --> T05
    T03 --> T06["T06 (M5)<br/>集成验收"]
    T04 --> T06
    T05 --> T06
```

> 并行提示：T04（前端）与 T05（备份/百科）在 T02/T03 完成后可并行开发，仅 T06 需等待全部完成。

---

## 6. 依赖包清单

### 6.1 Python（`requirements.txt`，固定镜像 tag 对应的兼容版本）

```
fastapi>=0.110,<1.0            # Web 框架 + OpenAPI
uvicorn[standard]>=0.27,<1.0   # ASGI 服务器（单进程托管 API + 静态）
pydantic>=2.5,<3.0             # 数据模型与校验
python-multipart>=0.0.9         # multipart 文件上传
Pillow>=10.0,<12.0             # 缩略图、EXIF 读取、GPS 剥离
```

> 说明：`sqlite3`、`datetime`、`json`、`hashlib`、`threading`、`pathlib` 均为 Python 标准库，无需安装。
> `requirements-dev.txt`（QA 用）：`pytest`, `httpx`, `pytest-cov`。

### 6.2 前端（`web/package.json`）

```json
{
  "dependencies": {
    "react": "^18.2.0",
    "react-dom": "^18.2.0",
    "react-router-dom": "^6.22.0",
    "echarts": "^5.5.0",
    "echarts-for-react": "^3.0.2"
  },
  "devDependencies": {
    "vite": "^5.2.0",
    "@vitejs/plugin-react": "^4.2.0",
    "typescript": "^5.4.0",
    "@types/react": "^18.2.0",
    "@types/react-dom": "^18.2.0"
  },
  "scripts": {
    "dev": "vite",
    "build": "tsc -b && vite build",
    "preview": "vite preview"
  }
}
```

> 说明：不引入 MUI/Tailwind/状态管理库，`ChildContext` + 原生 CSS 即可满足需求，保持最小依赖。

### 6.3 系统级依赖

- **SQLite ≥ 3.34.0**：FTS5 `trigram` tokenizer 的最低版本；Python 3.11 官方镜像通常内置 ≥ 3.37，构建时校验 `sqlite3.sqlite_version`。若低于 3.34，回退 `unicode61`（见 §7.11）。
- **Python 3.11+**（基础镜像 `python:3.11-slim`）。
- **Node.js 20 LTS**（仅多阶段构建 stage1，`node:20-alpine`）。
- **Docker Engine + Docker Compose v2**（Windows 主力机，x86_64）。
- **Windows 宿主**：`D:\baby-growth\data` 目录存在且属主对齐容器 uid=1000（`icacls` 或 Docker Desktop 文件共享配置）；Syncthing 排除规则命中 `*.db / *-wal / *-shm`（R-01）。

---

## 7. 共享知识（跨文件硬约定 · 工程师必须遵守）

### 7.1 命名规范
- Python：文件/函数/变量 `snake_case`，类 `PascalCase`；DB 表名复数 `snake_case`，字段 `snake_case`。
- 前端：组件文件与组件名 `PascalCase`（`GrowthChart.tsx`），函数/变量 `camelCase`，类型定义集中在 `src/types/index.ts`。
- API 路径 `kebab-case`（`/api/growth/records`），query/body 参数 `snake_case`（与 DB 字段一致，前端类型保留同名以便直传）。
- 常量统一在 `app/core/constants.py` 与 `web/src/.../constants.ts` 定义，**禁止散落硬编码**。

### 7.2 错误码与统一响应
- 所有 API 返回 `{code:int, data:any, message:str}`；`code=0` 成功。
- 错误码表：`0` 成功；`40001` 参数校验失败；`40101` 未授权（口令错误/缺失）；`40401` 资源不存在；`40901` 唯一约束冲突（生长记录日期重复）；`50001` 内部错误（含 DB/integrity 失败）。
- 全局异常处理器在 `app/api/errors.py` 统一包装，Service/Repo 抛业务异常（`ApiError(code, message, http_status)`），Router 不手写错误响应。

### 7.3 `child_id` 全局过滤规则
- 前端：`ChildContext` 持有当前 `child_id`（`localStorage` 持久化），所有业务请求显式携带。
- 后端：`deps.py` 校验 `child_id` 存在；**所有业务 Repository 查询强制 `WHERE child_id = ?`**（生长/大事记/照片）。
- 例外（不按孩子隔离）：`children` 自身、`recipes`（全局食谱，`child_id` 仅用于按当前月龄筛选推荐）、`encyclopedia`、`backup`。
- 合影：`photos.child_id` 可空；按孩子查相册时以 `photos.child_id = X` **并集** 经 `photo_links` 关联到属于 X 的大事记/食谱的照片；同一文件只存一份。

### 7.4 路径常量（`app/config.py`，容器内）
```
DATA_ROOT        = /data                       # 由 env 覆盖，宿主机 D:\baby-growth\data
DB_PATH          = /data/db/growth.db
PHOTOS_DIR       = /data/photos
ORIGINALS_DIR    = /data/photos/originals
THUMBS_DIR       = /data/photos/thumbs
RECYCLE_DIR      = /data/photos/recycle
ENCYCLOPEDIA_DIR = /data/encyclopedia
CURRENT_HTML     = /data/encyclopedia/current.html
INCOMING_DIR     = /data/encyclopedia/incoming
BACKUPS_DIR      = /data/backups
EXPORTS_DIR      = /data/exports
APP_PASSWORD     = env("APP_PASSWORD", "")     # 空字符串 = 关闭鉴权
APP_PORT         = 8080
```

### 7.5 WAL / PRAGMA / 事务
- 库级一次性：`PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;`（持久化，WAL 允许备份读与业务写并存）。
- 每连接：`PRAGMA foreign_keys=ON; PRAGMA busy_timeout=5000;`
- 并发写：应用内**单写者** `threading.Lock`，写事务用 `BEGIN IMMEDIATE` + 短事务（如"新建大事记+绑照片"原子提交），禁止长事务。
- 派生字段（月龄、矫正月龄）**不落库**，读时算，避免随时间漂移。

### 7.6 日期与数值格式
- 日期 TEXT：`YYYY-MM-DD`；时间戳 TEXT：`YYYY-MM-DD HH:MM:SS`（家庭本地时区，由 `TZ` env 统一）。
- 前端展示层格式化，后端存储与传输统一 ISO 形态；不使用 epoch。
- 月龄计算：`实际月龄 = (测量日 - 出生日) / 30.4375`；`矫正月龄 = max(0, 实际月龄 - (40 - 出生孕周)/4.345)`，仅当 `is_preterm=1` 且测量日对应月龄 ≤ 24 时应用（`full_term=40`，`weeks_per_month=4.345`，`cutoff=24`）。

### 7.7 `photo_links` 多态约定
- `entity_type ∈ {'milestone','growth','recipe'}`；`entity_id` 为对应表主键。
- 多态**不建物理外键**；Service 层负责校验 entity 存在、维护 `is_cover`（每实体至多一条 `is_cover=1`，切换封面时先清零再置位）。
- 删除实体时显式删除其 `photo_links`（或由 FK 级联的 photo 侧处理），**绝不删除照片物理文件**。

### 7.8 免责声明文案常量（R-22，全局常驻，禁止改写）
```
DISCLAIMER = "本文档为家庭育儿参考，不能替代医生面诊；如有异常请及时就医"
SOURCE_TEXT = "来源：美国儿科学会(AAP) + 崔玉涛 综合"
```
- 百科页底部、生长解读卡、食谱 ch05 提示卡、大事记里程碑提示，均须渲染 `DISCLAIMER`。
- 不做任何诊断/处方式功能；百科仅本地个人/家庭使用、不分发、不公网暴露。

### 7.9 照片文件命名与路径
- 原图：`originals/YYYY/MM/<YYYYMMDD_HHMMSS>_<sha256前8位>.<ext>`；缩略图：`thumbs/YYYY/MM/<同名>.webp`。
- 回收站：软删除时把原图与缩略图移入 `recycle/`（保留相对结构），`deleted_at` 置位；`restore` 反向移动并清空 `deleted_at`。
- `PhotoDto` **只暴露 `thumb_url` 和 `original_url`（详情用）**，任何列表接口不得返回 `file_path` 原图绝对/相对路径，不得返回 GPS 坐标。

### 7.10 WHO 参考数据（`seeds/who/who_reference.csv`）
- 位置：`seeds/who/who_reference.csv`（随代码仓库，只读 seed）。
- 格式：CSV，UTF-8，表头固定 `sex,age_months,indicator,p3,p50,p97`。
  - `sex`：`M` / `F`
  - `age_months`：整数 `0..24`（0 月龄 = 出生）
  - `indicator`：`weight`（kg）/ `length`（cm，身长/身高）/ `head_circumference`（cm）
  - `p3/p50/p97`：浮点数，对应该指标的第 3/50/97 百分位值
- 数据量：2 性别 × 25 月龄 × 3 指标 = **150 行**（+1 表头）。
- 来源：WHO Child Growth Standards（0–24 月龄，weight-for-age / length-for-age / head-circumference-for-age，男/女）。
- 导入：`app/scripts/import_who_csv.py` 按 `UNIQUE(sex,age_months,indicator)` 幂等 `INSERT OR REPLACE`。
- 用途：`/api/growth/curve` 按 `sex + metric` 取 age 0..24 参考带，与实测点同屏。

### 7.11 百科 FTS5 导入脚本规格（`app/scripts/import_encyclopedia.py`）
- **输入**：人工从资料库导出的**单文件自包含 HTML**（放置 `data/encyclopedia/incoming/`，路径经 API 或 CLI 传入）。
- **输出**：
  1. `data/encyclopedia/v/<version>/<version>.html` —— 该版本 HTML 留档；
  2. `data/encyclopedia/current.html` —— 指向当前版本（复制或软链）；
  3. `data/encyclopedia/version.json` —— `{version, source_url, imported_at, sha256, chapter_count, anchors}`；
  4. DB：`encyclopedia_versions` 新增记录（旧记录 `is_current=0`，新记录 `is_current=1`）；
  5. DB：`encyclopedia_fts` **重建**（DELETE ALL → 分批插入切块）。
- **分批解析策略**：
  1. 读全文 → 算整体 `sha256`；若该 `sha256` 已存在 → 幂等跳过；
  2. 按章标记（`<h1/h2 id="ch01..ch16">` 或注释锚点）切成 16 章 + 附录（术语表 glossary / 决策表 decisions / 速查表 quickref），统计 `chapter_count`；
  3. 每章按 `id="..."` 二级锚点切成 200–500 字的块，每块产出 `chapter, anchor, title, content`；
  4. 分批事务：每 50 块一次 `BEGIN IMMEDIATE … commit`，避免单事务过大；
  5. 全部分块成功后，切换 `current.html` 指针、写 `version.json`、更新 `is_current`；
  6. **冒烟验证**：MATCH 查询"辅食"须命中 `chapter='ch05'`，失败则回滚指针与 `is_current` 到上一版本；
  7. 深链锚点约定：`current.html#ch05`（辅食）、`current.html#ch_growth`（生长解读）。若实际 HTML 锚点命名不同，用脚本内 `ANCHOR_MAP` 常量做映射，**不改动业务深链**。
- **中文分词**：FTS5 用 `tokenize='trigram'`（SQLite ≥3.34，中文子串命中"辅食"）；若运行环境 SQLite <3.34，回退 `unicode61`，查询用双引号短语 MATCH。

### 7.12 备份约定（R-23/R-24）
- 只用 `sqlite3 .backup`（日常）/ `VACUUM INTO`（周/月 P1），**严禁 cp 活动库或三件套**。
- 快照命名：`db/daily/YYYYMMDD.db`、`db/weekly/YYYYWW.db`、`db/monthly/YYYYMM.db`；均以 `.db` 结尾（即使误入同步区也被排除规则命中）。
- 有效性门槛：`PRAGMA integrity_check` 返回 `ok` 才计入有效备份并写 `manifest.sha256`（格式 `<sha256>  <相对路径>` 每行一条）。
- 保留策略 P1：日 7 / 周 4 / 月 12；NAS 单向推送 `robocopy /MIR → Z:\backup\baby-growth`，禁止反向写回（P1 预留，P0 不实现）。
- 恢复步骤（P1 演练）：停应用 → 取快照校验 → 覆盖 `db/growth.db` 并删残留 `-wal/-shm` → 还原 assets → 启应用 → 核对儿童数/记录数/最近照片数/搜索"辅食"命中 ch05。

---

## 8. 待明确事项（附默认建议，不阻塞开发）

| # | 事项 | 默认建议（工程师照此实现，如有异议再调整） |
|---|---|---|
| 1 | 单一口令是否首版启用 | `APP_PASSWORD` 默认空（关闭），仅内网绑定；环境变量非空时启用，所有 `/api/*` 校验 `X-App-Password`。 |
| 2 | 百科 HTML 初始内容来源 | 镜像**不内置**百科正文，仅人工导出导入为唯一入口；首次启动百科为空属正常，导入后可用。 |
| 3 | 照片容量/NAS 剩余具体数值 | 按 2–6 GB/年估算；磁盘告警阈值保守设 80%，待实际使用再调（P2 监控预留）。 |
| 4 | 百科 HTML 实际锚点命名未知 | 脚本用 `ANCHOR_MAP` 常量映射，业务深链固定 `ch05`/`ch_growth`；导入时若锚点不匹配，提示但不阻断正文入库，仅深链降级为章节顶部。 |
| 5 | WHO 百分位精确数值来源 | 采用 WHO Child Growth Standards 官方 0–24 月龄标准值填 CSV；若工程难以及时取全 150 行，可先用月龄整点的权威近似值，保持 P3<P50<P97 单调且与性别/指标一致。 |
| 6 | 富文本 `description` 的渲染安全 | 存储 HTML，前端渲染前做 sanitize（白名单标签）；P0 可用简易 sanitize，避免脚本注入。 |
| 7 | 大事记富文本编辑实现 | P0 用轻量 textarea + 基础 Markdown/HTML 输入即可，不引入重型富文本编辑器（P2 可增强）。 |
| 8 | 备份容器 P0 行为 | `BACKUP_CRON_ENABLED=false` 时备份容器只驻留并确保目录结构就位；定时快照与 NAS 推送为 P1，代码骨架预留但默认不触发。 |
| 9 | 多语言/无障碍 | 全中文界面；P0 仅保证键盘可达的基本可访问性，不做完整 a11y 合规。 |

> 以上默认建议均已融入本设计，工程师可直接按此开工，无需等待确认。
