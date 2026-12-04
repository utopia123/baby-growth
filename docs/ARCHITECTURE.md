# 孩子成长记录应用 · 开发架构方案（供评估）

> 文档版本：v1.0 ｜ 作者：架构设计 ｜ 日期：2026-12-02
> 状态：架构方案（v1.0）。实现代码见 `app/` 与 `web/`。

---

## 结论摘要（先看这里）

| 问题 | 结论 | 一句话理由 |
|---|---|---|
| 部署形态 | **1 个应用容器 + 1 个备份容器**（docker-compose 编排） | 够简单，又把"备份"从业务进程里彻底解耦 |
| 技术栈 | FastAPI + SQLite + React(SPA) + ECharts | 轻、单进程可服务前端、生态成熟、迁移只需拷目录 |
| 数据库 | SQLite 单文件 + WAL 模式 | 零运维，正好匹配"轻量本地方案" |
| 图片 | 文件系统存储（非 BLOB），按期目录 + DB 元数据 | 备份/浏览/迁移直观，DB 保持小巧 |
| 百科集成 | **推荐"静态 HTML 内嵌 + FTS5 全文索引 + 锚点深链"混合方案** | 零解析脆弱性，又能搜索、能和业务联动 |
| 备份 | 容器内 `sqlite3 .backup` 一致性快照 → 单向推 NAS | Syncthing 排除 `*.db/-wal/-shm`，数据库**绝不能靠双向同步** |
| 数据落盘位置 | **专用目录，放在任何双向同步区之外** | 从根上避开 Syncthing 冲突，这是全案最关键的一条 |
| 访问安全 | 内网绑定 + 可选单一口令，不做多用户系统 | 家庭场景够用，别为认证引入复杂度 |

**一句话总体判断**：这是一个"单机单库、以文件目录为核心资产"的应用。成败不在业务功能，而在**数据落盘位置、备份一致性、NAS 单向同步**这三件事上——方案已围绕它们做了硬约束设计。

---

## 1. 总体架构

### 1.1 架构图

```mermaid
graph TB
    subgraph Client["访问端（家庭内网 / 可选外网入口）"]
        Browser["浏览器<br/>手机 / PC / 平板"]
    end

    subgraph Host["Docker Host（Windows 主力机 或 绿联 NAS）"]
        subgraph AppC["app 容器：FastAPI + 静态 SPA（单进程）"]
            UI["静态前端 React SPA<br/>/"]
            API["API 路由层<br/>/api/*"]
            Svc["业务服务层<br/>成长·大事记·照片·食谱·百科"]
            Repo["数据访问层<br/>sqlite3 + Repository + FTS5"]
            UI -->|fetch JSON| API
            API --> Svc
            Svc --> Repo
        end
        subgraph BkC["backup 容器：定时一致性快照"]
            Cron["定时调度<br/>.backup + 轮转 + 校验"]
        end
    end

    subgraph Vol["宿主机绑定挂载目录（专用路径，明确不在双向同步区）"]
        DB[("growth.db<br/>SQLite · WAL")]
        Photos["photos/<br/>originals + thumbs"]
        Wiki["encyclopedia/<br/>HTML + version.json"]
        Baks["backups/<br/>快照db + 资料包 + 校验清单"]
    end

    subgraph NAS["绿联 NAS（映射 Z 盘）"]
        NASBak["/backup/baby-growth<br/>单向接收（只读推送）"]
        Sync["Syncthing 双向同步区<br/>排除 *.db / -wal / -shm"]
    end

    Browser -->|HTTP| UI
    Browser -->|HTTP| API
    Repo --> DB
    Svc --> Photos
    Svc --> Wiki
    Cron -->|一致性快照| DB
    Cron -->|增量打包| Photos
    Cron -->|打包| Wiki
    Cron -->|写入| Baks
    Baks -->|单向 rsync / robocopy| NASBak
    Sync -.->|明确排除数据目录| Vol
```

### 1.2 技术栈选型与理由

| 层 | 选型 | 理由 | 放弃的替代 |
|---|---|---|---|
| 后端 | **Python + FastAPI** | 单进程即可同时托管 API 与静态前端；自动生成 OpenAPI 文档（长期可维护性好）；启动快、依赖少 | Django（太重）、Go（开发效率略低） |
| 数据库 | **SQLite（WAL 模式）** | 零运维、单文件、天然适配"备份/迁移=拷文件"的核心诉求 | PostgreSQL（运维重、违背轻量原则） |
| 数据访问 | **原生 sqlite3 + 轻量 Repository 封装** |  schema 小；需要直接控制 PRAGMA(WAL/FK/busy_timeout)、`.backup`、FTS5；依赖最少 | 全量 ORM（对 SQLite 特有能力是负担） |
| 前端 | **React + Vite，构建为静态文件** | 图表/照片管理需要交互；构建产物是纯静态，后端一并托管 → 部署只有一个容器 | SSR（无 SEO 需求，徒增复杂度） |
| 图表 | **ECharts** | 内置参考带/多序列/标记点，画 WHO 百分位曲线最省事 | Chart.js（画置信区间参考带更费劲） |
| 图片处理 | **Pillow** | 生成缩略图、读 EXIF、剥离 GPS 一步到位 | 外部图床/云处理（违背离线与隐私） |
| 全文检索 | **SQLite FTS5** | 数据库自带，零额外服务，离线可用 | Elasticsearch（重） |
| 备份 | **sqlite3 `.backup` + 增量 rsync/robocopy** | 一致性快照 + 只传变化，兼顾正确性与带宽 | 直接 cp 文件（见 §6.2，会不一致） |
| 编排 | **docker-compose（单文件）** | 一条 `docker compose up -d` 起全栈，迁移就是拷目录 | K8s（严重过度设计） |

### 1.3 为什么这样便于部署 / 备份 / 迁移

- **部署**：全栈收敛为 1 个镜像 + 1 份 compose；无独立前端服务器、无独立数据库服务。
- **备份**：所有"状态"都落在宿主机几个绑定挂载目录里；数据库单文件 + 一致性快照；图片是普通文件。
- **迁移**：换机器 = 拷 `data/` 目录 + `docker compose up -d`，无需导出导入数据库。
- **隔离**：数据目录**不在** 任何双向同步区，从物理上避免 Syncthing 写坏 SQLite（详见 §6.1）。

---

## 2. 模块划分

### 2.1 后端分层（职责与边界）

```mermaid
classDiagram
    class RouterLayer {
        +children_api
        +growth_api
        +milestone_api
        +photo_api
        +recipe_api
        +encyclopedia_api
        +backup_api
    }
    class ServiceLayer {
        +ChildService
        +GrowthService
        +MilestoneService
        +PhotoService
        +RecipeService
        +EncyclopediaService
        +BackupService
    }
    class RepositoryLayer {
        +BaseRepo
        +GrowthRepo
        +PhotoRepo
        +FtsRepo
    }
    class StorageLayer {
        +SQLiteConn
        +FileStore
    }
    RouterLayer --> ServiceLayer : 调用
    ServiceLayer --> RepositoryLayer : 调用
    ServiceLayer --> StorageLayer : 文件读写
    RepositoryLayer --> StorageLayer : SQL 执行
```

| 层 | 职责 | 明确不负责 |
|---|---|---|
| Router 层 | HTTP 参数校验、路由分发、错误码封装 | 业务规则、SQL |
| Service 层 | 业务规则（如矫正月龄计算、百科联动、照片关联） | HTTP 细节、SQL 拼写 |
| Repository 层 | SQL 与 FTS 查询封装、事务边界 | 业务判断 |
| Storage 层 | SQLite 连接管理（PRAGMA）、文件系统读写 | 任何业务逻辑 |

### 2.2 前端页面模块清单

| 模块 | 页面/组件 | 核心职责 | 与其他模块边界 |
|---|---|---|---|
| 儿童档案 | 档案列表/切换器 | 多孩子切换、出生日期/孕周录入 | 全局上下文，所有模块按 `child_id` 过滤 |
| 成长曲线 | 记录录入 + 曲线页 | 体重/身长/头围录入；按矫正月龄绘制 WHO 百分位曲线；**侧栏给出百科解读提示** | 读 `growth_records`；调用百科深链 |
| 大事记 | 时间线页 | 按时间倒序展示里程碑；富文本描述；关联照片 | 通过 `photo_links` 挂照片 |
| 照片管理 | 相册页 | 上传、缩略图浏览、按时间/孩子筛选、拍摄影元数据展示 | 写 `photos` + 文件；供其他模块引用 |
| 食谱管理 | 食谱列表/详情 | 食材、步骤、适用月龄筛选；**关联百科 ch05 辅食添加原则** | 读 `recipes`；调用百科深链 |
| 育儿百科 | 百科阅读页 | 内嵌自包含 HTML 阅读 + FTS5 搜索 + 章节锚点跳转 | 只读百科目录，不改业务数据 |
| 设置/备份 | 管理页 | 触发手动快照、查看备份状态、导入新版百科、数据导出 | 调用 `backup_api` / 百科导入脚本 |

**边界原则**：业务模块只通过 `photo_links` 与照片发生关系；百科模块只读、不写业务表，联动靠"深链 + 提示卡"而非改百科原文。

---

## 3. 数据模型

### 3.1 实体关系图

```mermaid
erDiagram
    CHILDREN ||--o{ GROWTH_RECORDS : "拥有"
    CHILDREN ||--o{ MILESTONES : "拥有"
    CHILDREN ||--o{ PHOTOS : "归属"
    RECIPES  ||--o{ RECIPE_INGREDIENTS : "包含"
    PHOTOS   ||--o{ PHOTO_LINKS : "被关联"
    MILESTONES ||--o| PHOTO_LINKS : "封面/配图"
    ENCYCLOPEDIA_VERSIONS ||--o{ ENCYCLOPEDIA_FTS : "索引于"

    CHILDREN {
        int id PK
        string name
        string birth_date "ISO 日期"
        string sex "M/F"
        bool is_preterm
        int gestational_weeks "出生孕周"
        string due_date "预产期, 矫正月龄备选"
    }
    GROWTH_RECORDS {
        int id PK
        int child_id FK
        string measured_at "ISO 日期"
        real weight_kg
        real length_cm
        real head_circumference_cm
        real age_months_corrected "矫正月龄(读时计算)"
        string notes
    }
    MILESTONES {
        int id PK
        int child_id FK
        string occurred_at
        string title
        string category
        string description
    }
    PHOTOS {
        int id PK
        int child_id FK "可空"
        string file_path "相对路径"
        string thumb_path
        string taken_at
        string sha256 "去重/完整性"
        bool gps_stripped
    }
    PHOTO_LINKS {
        int id PK
        int photo_id FK
        string entity_type "milestone/growth/recipe"
        int entity_id
    }
    RECIPES {
        int id PK
        string title
        int min_age_months
        int max_age_months
        string steps_json
        int cover_photo_id FK
    }
    RECIPE_INGREDIENTS {
        int id PK
        int recipe_id FK
        string name
        string quantity
        bool allergen_flag
    }
    ENCYCLOPEDIA_VERSIONS {
        int id PK
        string version
        string file_name
        string sha256
        bool is_current
        string imported_at
    }
    ENCYCLOPEDIA_FTS {
        int rowid PK
        string chapter "ch01..ch16"
        string anchor "锚点,供深链"
        string title
        string content "FTS5 虚拟表"
    }
```

### 3.2 表清单与关键约束

| 表 | 主键 | 关键外键 | 索引要点 |
|---|---|---|---|
| `children` | `id` | — | 无（记录少） |
| `growth_records` | `id` | `child_id → children.id` | **`(child_id, measured_at)` 复合索引**（曲线查询主路径） |
| `milestones` | `id` | `child_id` | `(child_id, occurred_at)` |
| `photos` | `id` | `child_id`（可空） | `(child_id, taken_at)`；**`sha256` 唯一索引**（防重复上传） |
| `photo_links` | `id` | `photo_id` | `(entity_type, entity_id)`；`(photo_id)` |
| `recipes` | `id` | `cover_photo_id`（可空） | `(min_age_months, max_age_months)` |
| `recipe_ingredients` | `id` | `recipe_id` | `(recipe_id)` |
| `encyclopedia_versions` | `id` | — | `is_current` 部分唯一索引（保证只有一个当前版本） |
| `encyclopedia_fts` | `rowid` | — | FTS5 虚拟表，按 `chapter, anchor, title, content` 建索引 |
| `schema_meta` | `key` | — | 存放 `user_version`，用于后续迁移 |

### 3.3 关键设计说明

- **多孩**：单库 + `child_id` 外键，前端全局过滤器统一注入；不拆分多库，迁移更简单。
- **矫正月龄**：**只存原始孕周/预产期**，矫正月龄在读取时由 Service 层计算（`矫正月龄 = 实际月龄 − (40 − 出生孕周)/4.345`，一般用到 2 岁），避免派生字段随时间漂移。WHO 曲线 plotting 一律用矫正月龄（早产儿）。
- **照片多对多关联**：`photo_links` 用 `entity_type + entity_id` 多态关联，一张照片可同时挂在大事记和食谱上，避免为每种实体建一张关联表。
- **百科索引**：`encyclopedia_fts` 是 FTS5 虚拟表，导入时由一次性解析脚本从 HTML 生成，存 `chapter/anchor` 供深链，业务表不存百科正文。

### 3.4 数据一致性策略

| 场景 | 策略 |
|---|---|
| 外键约束 | 连接时 `PRAGMA foreign_keys=ON` |
| 并发写 | `PRAGMA journal_mode=WAL` + `PRAGMA busy_timeout=5000`；应用内单写者串行化 |
| 多表写入 | 显式事务（`BEGIN IMMEDIATE`），如"新建大事记 + 绑照片"原子提交 |
| 日期格式 | 统一 ISO 8601（`'YYYY-MM-DD'` / `'YYYY-MM-DD HH:MM:SS'`）存 TEXT |
| 派生字段 | 月龄、矫正月龄读时算，不落库 |
| 备份一致性 | 用在线备份 API（见 §6.2），不拷贝活动库文件 |
| 去重 | 照片 `sha256` 唯一，上传先算哈希命中则复用 |

---

## 4. 数据与图片存储

### 4.1 SQLite 单文件策略

- 主库 `growth.db`，开启 **WAL 模式**：读写不互斥，备份容器读快照时业务容器仍可写。
- **为什么 WAL 下不能只 cp 主文件**：WAL 模式下已提交事务先写在 `-wal` 文件里，稍后才 checkpoint 回主库；直接 `cp growth.db` 会漏掉最近提交，甚至在 checkpoint 中途拷到撕裂页 → 快照不一致/损坏。必须走 §6.2 的一致性快照。
- 单文件备份法：一致性快照产出的 `.db` 是自包含的单文件（快照时已合并 WAL），可直接拷贝迁移。

### 4.2 图片存文件系统而非 BLOB 的理由

| 维度 | 文件系统（选） | BLOB 入 SQLite（弃） |
|---|---|---|
| 浏览/迁移 | 资源管理器直接看，可单独 rsync | 必须经应用导出 |
| DB 体积 | DB 保持几 MB，快照极快 | DB 膨胀到数 GB，每日快照代价高 |
| 备份粒度 | 图片可增量同步，只传新增 | 每次快照都要带上全部图片字节 |
| 性能 | 缩略图走文件缓存，无需查库 | 大字段拖慢查询与备份 |

### 4.3 目录布局与取舍

```
<专用数据根，例如 D:\baby-growth\data>   ← 明确不在任何双向同步区
├── db/
│   └── growth.db                # SQLite 主库（同步排除 *.db/-wal/-shm）
├── photos/
│   ├── originals/YYYY/MM/       # 原图，文件名 YYYYMMDD_HHMMSS_<sha8>.ext
│   └── thumbs/YYYY/MM/          # 缩略图（WebP，长边 800px）
├── encyclopedia/
│   ├── current.html             # 当前版本自包含 HTML
│   ├── v/<version>/             # 历史版本留存
│   └── version.json             # 版本/来源/sha256/导入时间
├── backups/
│   ├── db/daily/  weekly/  monthly/   # 一致性快照 .db
│   ├── assets/YYYYMMDD/                # 图片+百科打包（增量/全量）
│   └── manifest.sha256                 # 校验清单
└── exports/                           # 手动导出 JSON/CSV
```

**按日期 vs 按儿童分组的取舍**：

| 方案 | 优点 | 缺点 | 结论 |
|---|---|---|---|
| 按儿童分组 | 单孩导出直观 | 二胎合影/跨孩照片归属难定，易重复存放 | 弃 |
| **按日期分组 + DB 驱动虚拟相册** | 文件只存一份；合影天然支持；按孩子/大事记归类交给 `photo_links` | 在文件管理器里看不到"按孩子"目录 | **选** |

### 4.4 原图 / 缩略图 / EXIF / 容量

- **原图**：无损保留，仅用于归档与下载；不直接喂给前端列表。
- **缩略图**：Pillow 生成 WebP（长边 800px，质量 80），列表页只读缩略图。
- **EXIF 隐私**：入库时读取拍摄时间用于 `taken_at`；**默认剥离 GPS/位置信息**（`gps_stripped=1`），保留相机朝向/时间；原图归档保留但永不对外暴露；提供"一键清除所有原图 GPS"维护动作。
- **关联方式**：`photos` 存相对路径，业务实体通过 `photo_links` 引用 `photo_id`；删照片走软删除（`deleted_at`），不立即删物理文件，进回收站目录，定期清理。
- **容量估算**：约 20~40 张/月 × 3~5MB ≈ **2~6 GB/年原图**；5 年约 10~30 GB。DB + FTS < 10MB。真正的容量压力在图片，NAS 完全够用；需加磁盘占用监控告警。

---

## 5. 育儿百科集成方案

### 5.1 已核实的内容形态（作为设计依据）

来源：一份自包含的育儿百科 HTML（0~6 岁，16 章、48 条术语表、13 条决策心法、14 项可操作方法、多张速查决策表）。形态为**单个自包含 HTML**：约 16 章（ch01 新生儿护理 ~ ch16 就诊决策）、48 条术语表、13 条决策心法、14 项可操作方法、多张速查决策表；每章为"核心要点 / 关键概念 / 思维模型 / 反模式 / 关键要点 / 关联章节"结构；含 WHO 生长曲线与百分位、矫正月龄、辅食添加（满6月龄、富铁起步、单一引入观察3~5天）、里程碑、发热按体重用药等。**明确标注"不能替代医生面诊"**。

> 注：该内容为使用者自行准备的第三方资料，不随本项目分发；仓库仅提供导入与检索能力，不包含任何百科正文。使用者需自行确认内容的合法来源与使用范围。

### 5.2 三种候选方案对比

| 维度 | A. 全文检索入库(FTS5) | B. 结构化拆分入库 | C. 静态 HTML 嵌入 | **推荐：A+C 混合** |
|---|---|---|---|---|
| 解析工作量 | 中（一次性脚本） | 高（章节/术语/表格全建模） | 极低 | 低-中 |
| 离线可用 | 是 | 是 | 是 | 是 |
| 搜索能力 | 强 | 中 | 弱（仅浏览器 Ctrl+F） | **强** |
| 业务联动 | 中（靠锚点） | 强（字段级关联） | 弱 | **中-强（锚点深链+提示卡）** |
| 抗内容更新 | 中（重新解析） | 弱（结构一变就崩） | **强（换文件即可）** | 强（HTML 原样 + 索引可重建） |
| 版权风险 | 中（存正文） | 中 | 低（原样本地存） | 低-中 |
| 结论 | 作为搜索底座 | MVP 不做，ROI 低 | 作为阅读底座 | **采纳** |

**推荐理由**：B 方案要对一个会更新的自包含 HTML 做脆弱的结构解析，维护成本高、收益不足以覆盖；A+C 混合既保留 HTML 原样（抗更新、离线、低版权风险），又用 FTS5 补上搜索与深链，正好满足"生长页 WHO 解读提示""食谱页关联 ch05"这类联动，是性价比最高的落地路径。

### 5.3 导入 / 同步机制与离线可用

1. **导出**：使用者自行准备该自包含 HTML 并放到本地（一次性人工动作）。
2. **导入**：放入 `encyclopedia/incoming/`，运行导入脚本 → 校验 sha256 → 存为 `encyclopedia/v/<version>/` → 更新 `version.json` 与 `is_current` → 重建 `encyclopedia_fts`（按 `ch01..ch16` 切分并保留锚点）。
3. **离线**：百科全文与索引都在容器内，运行时**不调用任何在线 API**，断网完全可用。
4. **切换**：`current.html` 用软链/复制指向当前版本，前端固定读它；旧版本留档可回滚。

### 5.4 版本与更新机制

- `version.json` 记录 `{version, source_url, imported_at, sha256, chapter_count}`。
- 更新 = 导入新版本目录 → 指针切换 → 索引重建 → 冒烟验证（搜索"辅食"能命中 ch05）；失败则回滚指针。
- 手动触发（管理页按钮或命令），不做自动联网拉取，避免不可控变更和版权风险。

### 5.5 与四大业务的联动点

| 业务页 | 联动方式 | 落地做法 |
|---|---|---|
| 成长曲线 | WHO 百分位/矫正月龄解读提示 | 侧栏"解读卡"用策展文本 + 深链 `current.html#ch_growth`；不解析原文 |
| 食谱管理 | 辅食添加原则 | 食谱详情顶部提示"满6月龄、富铁起步、单一引入观察3~5天"，深链 `current.html#ch05` |
| 大事记 | 里程碑参考 | 录入页提示"参考里程碑"，深链对应章节 |
| 照片管理 | 无强联动 | 保持独立，避免为联动而联动 |

> 策展提示文本单独放 `tips.json`（少量人工编写），与百科正文解耦：**正文更新不影响提示，提示更新不改正文**。

### 5.6 版权与免责

- **仅本地个人/家庭使用，不二次分发、不公网暴露、不商业化**。
- 保留原始出处与作者信息（AAP + 崔玉涛 综合），`version.json` 记录来源 URL。
- 百科页与联动提示常驻显示"**本文档为家庭育儿参考，不能替代医生面诊；如有异常请及时就医**"。
- 不做任何"诊断/处方"式功能，只做参考与提醒。

---

## 6. 备份与迁移策略（重点）

### 6.1 硬约束：数据库不能靠 Syncthing 双向同步

- 用户环境对某目录做双向同步，且**明确排除 `*.db / -wal / -shm`**——这是对的，SQLite 文件参与双向同步必然写坏。
- 由此推出两条不可妥协的设计：
  1. **应用数据根目录必须放在双向同步区之外**（如 `D:\baby-growth\data`），从物理上隔离。
  2. **数据库到 NAS 只能单向推送**（rsync/robocopy），绝不双向；推送目标是专用备份目录，不进 Syncthing 同步区。
- 快照文件名统一以 `.db` 结尾，双重保险：即使误放入同步区也会被排除规则命中。

### 6.2 为什么不能只 cp 文件：一致性快照的正确做法

| 方法 | 一致性 | 评价 |
|---|---|---|
| `cp growth.db` | ✗ | WAL 未 checkpoint 会丢事务；可能撕裂页 → 损坏 |
| `cp growth.db + -wal + -shm` | ✗ | 三文件在拷贝间隔中可能变化，仍不可靠 |
| **`sqlite3 growth.db ".backup '/path/snap.db'"`** | ✓ | **推荐**：在线备份 API，内部处理锁与一致性，产出自包含单文件 |
| `sqlite3 growth.db "VACUUM INTO '/path/snap.db'"` | ✓ | 可选：同时压缩，适合周/月全量；长事务对写有短暂影响 |

**结论**：日常用 `.backup`（对业务影响最小），周/月归档可用 `VACUUM INTO` 压缩。快照后必须跑 `PRAGMA integrity_check` 验证，通过才计入有效备份。

### 6.3 备份目录组织与保留策略

```
backups/
├── db/
│   ├── daily/   YYYYMMDD.db     # 保留 7 天
│   ├── weekly/  YYYYWW.db       # 保留 4 周（VACUUM INTO 压缩）
│   └── monthly/ YYYYMM.db       # 保留 12 月（压缩）
├── assets/YYYYMMDD/             # 图片+百科：增量 rsync，仅传变化
└── manifest.sha256              # 每日校验清单
```

| 类型 | 频率 | 保留 | 方法 |
|---|---|---|---|
| 日快照 | 每日 02:00 | 7 份 | `.backup` + integrity_check |
| 周归档 | 每周日 03:00 | 4 份 | `VACUUM INTO` |
| 月归档 | 每月 1 日 04:00 | 12 份 | `VACUUM INTO` |
| 图片/百科 | 每日（增量） | 版本化 + 删除延迟 | `rsync --checksum` / `robocopy /MIR`（**仅推送方向**） |

### 6.4 存放到 NAS（单向）

- 容器内备份任务生成快照到 `backups/`；宿主机计划任务（Windows 任务计划 / compose sidecar）**单向**推送到 `Z:\backup\baby-growth`。
- 命令思路（示例，非业务代码）：
  ```bash
  # 一致性快照（容器/备份容器执行）
  sqlite3 /data/db/growth.db ".backup '/data/backups/db/daily/$(date +%Y%m%d).db'"
  sqlite3 /data/backups/db/daily/$(date +%Y%m%d).db "PRAGMA integrity_check;"  # 必须返回 ok
  # 增量推送到 NAS（单向，宿主执行；Linux 侧 rsync 示例）
  rsync -a --checksum /data/backups/ /z/backup/baby-growth/backups/
  # Windows 宿主可用 robocopy /MIR 指向 Z:\backup\baby-growth（严格单向）
  ```
- **禁止**在 NAS 端对备份目录做反向写回；NAS 备份目录不加入 Syncthing。

### 6.5 一键恢复与迁移步骤

1. **停应用**：`docker compose down`（确保无写进程）。
2. **选快照**：从 NAS 取回目标 `.db`（先 `integrity_check`）。
3. **还原库**：将快照覆盖为 `data/db/growth.db`；删除残留 `-wal/-shm`。
4. **还原资产**：rsync 回 `photos/`、`encyclopedia/`。
5. **启动**：`docker compose up -d`；访问健康检查 `/healthz`。
6. **验证**：核对儿童数、生长记录条数、最近照片数；搜索"辅食"命中 ch05。
7. **迁移到新机**：拷 `data/` + compose + `.env` → 新机 `up -d` → 同上验证。**不依赖旧机任何状态**。

### 6.6 备份校验与演练

- 每次快照写入 `manifest.sha256`（`sha256sum *.db` + 图片清单），推送后校验 NAS 端校验和一致。
- 监控：备份任务失败告警（日志 + 可选 Webhook），连续 2 天无成功快照即告警。
- **季度演练**：把最新快照恢复到临时目录并启动一个临时实例，跑完整性 + 抽样业务校验，记录演练结果。备份"能恢复"才算数。

---

## 7. 部署形态

### 7.1 docker-compose 目录结构

```
baby-growth/
├── docker-compose.yml
├── .env                       # TZ、端口、备份保留参数
├── Dockerfile                 # 多阶段：build 前端 → 拷贝静态进镜像
├── app/                       # 后端源码（本方案阶段不创建）
├── web/                       # 前端源码（本方案阶段不创建）
└── data/                      # 所有状态（绑定挂载，唯一需要备份的目录）
    ├── db/  photos/  encyclopedia/  backups/  exports/
```

### 7.2 卷映射（必须挂出的目录）

| 容器路径 | 宿主机路径 | 是否必须挂出 | 说明 |
|---|---|---|---|
| `/data/db` | `data/db` | **必须** | SQLite 主库，持久化核心 |
| `/data/photos` | `data/photos` | **必须** | 原图与缩略图 |
| `/data/encyclopedia` | `data/encyclopedia` | **必须** | 百科 HTML 与索引元数据 |
| `/data/backups` | `data/backups` | **必须** | 快照与校验清单 |

### 7.3 端口 / 网络 / 健康 / 权限 / 平台

- **端口**：宿主 `8080:8080`，仅绑定内网地址（如 `127.0.0.1:8080:8080` 或内网 IP），需要外网时再叠反向代理 + 口令，不直接暴露公网。
- **网络**：默认 bridge，无需自定义网络（两容器共享 data 卷即可）。
- **健康检查**：`GET /healthz` 返回 DB 连接与 integrity 简检；compose `healthcheck` + `depends_on: condition: service_healthy`。
- **非 root**：镜像内创建 `uid 1000` 用户运行，宿主机 `data/` 属主对齐 1000，避免权限问题与容器逃逸风险。
- **seed 数据**：首次启动可导入 WHO 参考曲线数据（CSV，只读）与一份百科 HTML；通过初始化脚本幂等执行。
- **平台兼容**：Windows 宿主为 x86_64，主线部署在此；若改跑 NAS（可能 ARM），需构建 **multi-arch 镜像（amd64 + arm64）**。Python/Pillow/ECharts 均跨架构，风险低；建议优先部署在 Windows 主力机，NAS 仅作备份目标。

---

## 8. 技术取舍表（关键决策）

| # | 决策 | 选了什么 | 放弃了什么 | 理由 |
|---|---|---|---|---|
| 1 | 数据访问 | 原生 sqlite3 + 薄 Repository | 全量 ORM | 需直接控制 PRAGMA / `.backup` / FTS5；schema 小，ORM 收益低 |
| 2 | 容器数 | 1 应用 + 1 备份（共 2） | 单容器 / 微服务多容器 | 备份解耦但不过度拆分；2 个容器仍足够简单 |
| 3 | 前端形态 | React SPA 静态托管 | SSR / 服务端模板 | 图表与相册交互重；静态产物后端直出，部署最简 |
| 4 | 图表库 | ECharts | Chart.js | WHO 百分位参考带/多序列，ECharts 现成能力更省事 |
| 5 | 认证 | 内网绑定 + 可选单一口令 | 完整多用户/注册系统 | 家庭场景够用，避免认证复杂度吞噬开发量 |
| 6 | 图片存储 | 文件系统 + DB 元数据 | BLOB 入 SQLite | 备份/迁移/浏览直观，DB 保持小巧（见 §4.2） |
| 7 | 图片压缩 | 原图归档 + WebP 缩略图 | 仅原图 / 全量有损压缩 | 兼顾归档保真与列表性能；原图不对外暴露 |
| 8 | 数据落盘位置 | 专用目录，移出双向同步区 | 放在双向同步区内 | 从根上避免 Syncthing 写坏 SQLite（全案最关键） |
| 9 | 备份方法 | `.backup` / `VACUUM INTO` | cp / cp 三件套 | 只有一致性快照能保证可恢复（见 §6.2） |
| 10 | 百科集成 | 静态 HTML + FTS5 混合 | 结构化拆分入库 / 纯 iframe | 抗更新、离线、可搜索、可联动，性价比最高 |
| 11 | 多孩模型 | 单库 + child_id | 每孩一库 | 迁移简单，切换统一 |
| 12 | 后端框架 | FastAPI | Flask / Django | 单进程托管静态 + 自动 API 文档，轻量且可维护 |

---

## 9. 风险清单

| # | 风险 | 严重度 | 影响 | 缓解措施 |
|---|---|---|---|---|
| 1 | 数据库损坏/丢失 | 高 | 全部记录不可恢复 | 一致性快照 + 日/周/月保留 + integrity_check + 季度演练 + NAS 异地副本 |
| 2 | 误删照片 | 高 | 珍贵影像丢失 | 软删除 + 回收站目录 + 图片多版本备份 + 延迟清理 |
| 3 | SQLite 并发与锁 | 中 | 写入报错/界面卡顿 | WAL + busy_timeout + 应用单写者串行 + 短事务 |
| 4 | 容器升级兼容性 | 中 | 升级后起不来/数据结构失配 | 固定镜像 tag；`schema_meta.user_version` 迁移脚本；升级前先做快照并验证可恢复 |
| 5 | 资料版权 | 中 | 侵权/不当传播 | 仅本地个人使用、不分发、不公网；保留出处；常驻免责声明 |
| 6 | 医疗免责 | 高 | 误被当作诊疗依据 | 全局"不能替代医生面诊"声明；不做诊断/处方功能；提示仅参考 |
| 7 | NAS 同步冲突 | 高 | SQLite 写坏/备份被双向篡改 | 数据移出同步区 + `*.db/-wal/-shm` 排除 + 备份单向推送 + NAS 备份目录不入同步 |
| 8 | 密钥/隐私 | 中 | 照片位置/家庭信息泄露 | EXIF GPS 剥离 + 内网绑定 + 无敏感密钥落盘 + 不做公网暴露 |
| 9 | 长期可维护性 | 中 | 数年后难以接手 | 轻量栈 + OpenAPI 文档 + 标准格式导出(JSON/CSV) + 本架构文档 |
| 10 | 备份从未验证 | 高 | 真出事时备份不可用 | manifest 校验 + 失败告警 + 季度恢复演练并留记录 |
| 11 | 图片容量增长 | 低-中 | 磁盘/NAS 空间耗尽 | 缩略图 + 容量监控告警 + 明确保留策略 |

---

## 10. 分阶段落地建议（仅列范围，不排期细节）

### MVP（第一阶段，最小可用闭环）
- 儿童档案：单/多孩录入与切换。
- 成长记录：体重/身长/头围录入 + **WHO 百分位曲线展示**（按矫正月龄）。
- 大事记时间线：增删改 + 关联照片。
- 照片管理：上传、缩略图、按时间浏览、EXIF GPS 剥离。
- 食谱管理：食材/步骤/适用月龄的 CRUD 与筛选。
- 育儿百科：静态 HTML 内嵌阅读 + 基础 FTS 搜索 + ch05/生长章节深链提示。
- 备份：手动触发一致性快照 + 校验清单；目录结构就位。

### 第二阶段（稳固与联动）
- 定时自动快照（日/周/月）+ 单向推送 NAS + 失败告警。
- 百科策展提示卡完善（生长页 WHO 解读、食谱页辅食原则、大事记里程碑）。
- 多孩切换体验优化、相册按孩子虚拟分组。
- 一键恢复脚本与恢复演练流程固化。

### 第三阶段（增强与 longevity）
- 数据导出（JSON/CSV）与迁移向导。
- 照片去重、标签、人脸之外的高级检索（如按地点，需谨慎隐私）。
- 可选 PWA/移动端体验优化、外网安全访问（反向代理 + 口令）。
- 备份看板与容量趋势监控。

---

## 11. 待你确认的问题（Anything UNCLEAR）

| # | 问题 | 为何需要确认 |
|---|---|---|
| 1 | 数据目录最终放哪？（建议 `D:\baby-growth\data` 之类，**不在任何双向同步区**） | 直接决定 Syncthing 冲突风险，是全案前提 |
| 2 | 部署目标优先 Windows 主力机还是 NAS？ | 影响是否必须 multi-arch 镜像、备份推送方向 |
| 3 | 是否需要外网访问？ | 决定认证与端口暴露策略 |
| 4 | 百科 HTML 的导出方式：你能否手动从资料库下载？ | 决定导入是人工一次性还是需自动化（后者有版权/稳定性问题） |
| 5 | 单孩还是明确要多孩？ | 影响是否 MVP 就上 child_id 过滤（建议直接支持） |
| 6 | 照片容量预期与 NAS 剩余空间？ | 决定保留策略与告警阈值 |

> 以上结束后即可据此进入开发；在此之前**不写任何代码**。

---

*本方案中所有命令均为思路示例，不构成业务代码；确认后再进入实现阶段。*
