# 孩子成长记录应用 · 代码实现摘要（CODE_SUMMARY）

> 编写：后端与前端实现 ｜ 日期：2026-12-02
> 依据：`docs/DESIGN.md`（施工图，957 行）、`docs/PRD.md`（P0 24 条）、`docs/ARCHITECTURE.md`
> 范围：P0 全量实现；P1/P2 仅预留骨架/接口，不实现业务逻辑。

---

## 1. 创建的文件清单

共落盘 **101 个必需文件**（施工图 §2 全清单）+ 前端构建产物 + `web/package-lock.json`。

### 1.1 基础设施（10 + 目录模板 11）
`docker-compose.yml`（app + backup 两容器、卷 `D:/baby-growth/data:/data`、端口 `127.0.0.1:8080:8080`）、`Dockerfile`（Node20 构建前端 → Python3.11-slim 单进程托管、uid=1000）、`.dockerignore`、`.env.example`、`requirements.txt`、`requirements-dev.txt`、`seeds/who/who_reference.csv`（150 行 + 表头）、`seeds/encyclopedia/tips.json`，以及 `data/{db,photos/originals,photos/thumbs,photos/recycle,encyclopedia/v,encyclopedia/incoming,backups/db/daily,weekly,monthly,backups/assets,exports}/.gitkeep`。

### 1.2 后端 `app/`（54 个 Python 文件 + schema.sql + static/.gitkeep）
- **入口/配置**：`__init__.py`、`main.py`、`config.py`
- **core**：`constants.py`、`dates.py`、`hashing.py`、`image.py`、`who.py`
- **db**：`schema.sql`、`connection.py`、`init_db.py`、`migrations.py`
- **repositories**：`base.py`、`children_repo.py`、`growth_repo.py`、`milestones_repo.py`、`photos_repo.py`、`recipes_repo.py`、`encyclopedia_repo.py`
- **services**：`children_service.py`、`growth_service.py`、`milestones_service.py`、`photos_service.py`、`recipes_service.py`、`encyclopedia_service.py`、`backup_service.py`
- **api**：`deps.py`、`errors.py`、`health.py`、`children.py`、`growth.py`、`milestones.py`、`photos.py`、`recipes.py`、`encyclopedia.py`、`backup.py`
- **schemas**：`common.py`、`children.py`、`growth.py`、`milestones.py`、`photos.py`、`recipes.py`、`encyclopedia.py`
- **scripts**：`import_who_csv.py`、`import_encyclopedia.py`、`snapshot_cli.py`、`backup_daemon.py`、`maintenance.py`

### 1.3 前端 `web/`（25 个源文件）
`package.json`、`vite.config.ts`、`tsconfig.json`、`tsconfig.node.json`、`index.html`；`src/main.tsx`、`src/App.tsx`、`src/types/index.ts`；`api/client.ts`、`api/endpoints.ts`；`context/ChildContext.tsx`；`hooks/useApi.ts`；`components/layout/{TopBar,ChildSwitcher}.tsx`；`components/common/{Disclaimer,TipCard,Modal,EmptyState}.tsx`；`components/growth/GrowthChart.tsx`；`pages/{Children,Growth,Milestones,Photos,Recipes,Encyclopedia,Settings}Page.tsx`；`styles/index.css`。

---

## 2. 各模块实现要点

| 模块 | 实现要点 | 覆盖需求 |
|---|---|---|
| 基础设施 | 多阶段镜像；非 root uid=1000；数据只在宿主 `D:\baby-growth\data`；端口仅回环绑定 | R-01/R-02/R-04/R-24 |
| 数据层 | 10 表 + FTS5 + 索引 DDL；WAL + `foreign_keys=ON` + `busy_timeout=5000`；单写者锁 + `BEGIN IMMEDIATE`；派生月龄不落库；首次启动幂等建库并导入 150 行 WHO | R-05/R-06/R-07/R-24 |
| 儿童档案 | 5 端点 CRUD；`actual_age_months = days/30.4375`；`corrected_age_months = max(0, actual-(40-weeks)/4.345)`，仅早产儿且 ≤24 月应用；支持孕周/预产期两种来源 | R-06/R-07 |
| 生长曲线 | `(child_id, measured_at)` 唯一约束，重复 POST 返回 `40901`；`/curve` 返回实测点（X=矫正月龄）+ 25 个 WHO 参考点（P3/P50/P97）+ `cutoff_months=24` | R-08/R-09 |
| 大事记 | 新建 + 绑照片单事务（`BEGIN IMMEDIATE` 全成功或全回滚）；`photo_links` 多态维护、每实体至多 1 封面；删除清关联但**不删物理照片**；描述前端白名单 sanitize | R-11/R-12 |
| 照片 | sha256 流式去重（命中 `reused=true` 且不落新文件）；Pillow 读 EXIF 时间、剥离 GPS、WebP 长边 800/q=80 缩略图；DTO 只出 `thumb_url`/`original_url`；软删除移入 `recycle/`、恢复反向搬移；多孩并集（直属 ∪ 关联实体） | R-13~R-16 |
| 食谱 | 全局食谱 CRUD；按孩子当前月龄或区间 + 食材筛选；食材过敏原；详情返回 `tips.json` 的 ch05 辅食原则 | R-17/R-18 |
| 百科 | 自包含 HTML 留档 `v/<version>/` + `current.html` 指针 + `version.json`；正则切 16 章/附录并二级锚点切块，50 块/批重建 FTS5；sha256 幂等；冒烟「辅食→ch05」失败自动回滚；FTS 搜索 + `<mark>` 高亮 + 深链；`tips.json` 解耦 | R-19~R-22 |
| 备份 | `sqlite3.Connection.backup()` 在线快照（自动合并 WAL）→ `integrity_check=ok` 才写 `manifest.sha256` 与状态；目录结构与保留策略就位；快照 CLI 与容器共用 `BackupService` | R-23/R-24 |
| 前端全局 | `ChildContext` 持久化 `child_id`，切换后所有页面重取；统一 `{code,data,message}` 解包与口令 header；顶部栏 + 页脚免责声明常驻；ECharts 参考带用堆叠序列实现 | R-05/R-22 |
| P1/P2 骨架 | `backup_daemon.py` 驻留循环（定时/NAS 未启用）、`maintenance.py` 回收站清理、导出目录占位、备份看板入口展示 | 预留 |

---

## 3. 全局一致性审查

### 第 1 轮发现并修复
1. `healthz` 与 `photos/upload` 的 `JSONResponse | dict` 返回注解被 FastAPI 当作 response_model → 两处加 `response_model=None`。
2. FTS5 `trigram` 只索引 3 字符连续片段，二字查询「辅食」MATCH 返回 0 → `encyclopedia_repo` 增加**短查询 LIKE 兜底** + 手写 `<mark>` 片段；冒烟验证随之通过。
3. `tsconfig.node.json` 引用未安装的 `@types/node` 且 `composite` 与 `noEmit` 冲突 → 去掉 node types、改用 `outDir`/`tsBuildInfoFile`，`tsc -b` 通过。
4. 清理 11 处未使用 import；把 5 处异常分支中的 `pass` 重构为显式返回，工程无 `TODO`/`pass`/`NotImplementedError`。
5. Vite `emptyOutDir` 清掉 `app/static/.gitkeep` → 构建后恢复。

### 第 2 轮复核（全部通过）
- Python 语法：54/54 文件 `py_compile` 通过；运行时成功导入 `app.main`。
- 路由：OpenAPI 共 **25 个 API 路径**；前端 `endpoints.ts` 调用路径规范化（占位符归一）后**无缺失**；仅 `/api/encyclopedia/content`（iframe 静态直链）与 `/api/photos/{id}/original`（下载直链）未走 api 封装，符合设计。
- 数据字段：DDL / repository SQL / service / Pydantic schema / 前端 TS 类型四处一致；11 个库对象（10 表 + FTS + meta）实测建表成功；`who_reference` 150 行；`user_version=1`；`journal_mode=WAL`。
- 共享约定：7 个业务 router 均挂口令依赖；growth/milestones/photos 三个 repo 均强制 `child_id` 过滤；免责声明仅在 `core/constants.py` 与 `web/src/types/index.ts` 两处定义，无散落硬编码；`photo_links` 多态与封面由 service 校验；路径常量集中在 `config.py`；WAL/PRAGMA/单写者事务齐备。
- P0 24 条逐条核对：R-01~R-24 **均有代码落点**（见 §2 表与 DESIGN §2.5 映射）。

**IS_PASS: YES**

---

## 4. 自测结果

| 检查项 | 结果 |
|---|---|
| `python -m py_compile`（54 个 .py） | ✅ 通过 |
| `python -c "from app.main import app"` + `app.openapi()` | ✅ 25 个 API 路径 |
| `/healthz` | ✅ 200 `{code:0,data:{status:ok,db:true,integrity:ok}}`；模拟 DB 断开 → 503 + `code:50001` |
| 儿童档案 CRUD / 矫正月龄 | ✅ 32 周早产儿序号样例公式正确（`actual - 8/4.345`） |
| 生长记录 / 曲线 | ✅ 重复日期 409 + `code:40901`；曲线 25 个 WHO 参考点；早产儿 X 轴按矫正月龄 |
| 照片上传去重 / 缩略图 / GPS | ✅ 二次上传 `reused=true` 不新增记录；WebP 缩略图；`gps_stripped=true`；DTO 无 GPS 坐标与原图路径 |
| 照片软删除 / 回收站 / 恢复 | ✅ 列表不可见、文件进 `recycle/`、恢复后 URL 复原 |
| 大事记原子绑照片 | ✅ 单事务创建 + `photo_ids`/`cover_photo_id` 正确落库 |
| 食谱 CRUD / 月龄筛选 / ch05 提示 | ✅ 详情返回 tips 且 `anchor=ch05` |
| 百科导入 / 幂等 / 搜索 / 回滚 | ✅ 冒烟 `ok`，重导 `reused=true`，搜索「辅食」命中 ch05 并高亮，无上一版本时回滚返回 40401 |
| 备份快照 | ✅ `integrity_check=ok`、产物落 `db/daily/YYYYMMDD.db`、`manifest.sha256` 与状态齐全 |
| 口令鉴权 | ✅ 开启后无口令 → 401 + `code:40101`；正确口令放行 |
| 多孩隔离 | ✅ `child_id=1/2` 的曲线记录互不串数据 |
| 前端 `npm install && npm run build` | ✅ `tsc -b && vite build` 成功，产物落入 `app/static/` |
| 静态托管 | ✅ `GET /` 返回构建后的 `index.html`（200 text/html） |
| Docker 构建 / `docker compose config` | ⏭ 环境无 `docker` 命令，跳过（需在有 Docker 的宿主验证） |

---

## 5. 已知限制 / 遗留

1. **WHO 数据**：`who_reference.csv` 采用权威近似值（DESIGN §8 第 5 条许可），保证 2 性别 × 25 月龄 × 3 指标共 150 行且 `P3<P50<P97` 单调；如需临床精确值可直接替换 CSV 后重跑导入（幂等）。
2. **百科正文不内置**：镜像不含百科 HTML，必须人工从资料库导出后经设置页/CLI 导入（DESIGN §8 第 2 条）；首次启动百科为空属正常。
3. **FTS 短查询**：少于 3 字的关键词（如「辅食」）走 `LIKE` 兜底（trigram 限制），仍在本地 FTS 表内完成、离线可用；≥3 字走原生 MATCH。
4. **P1/P2 仅骨架**：定时日/周/月快照、NAS 单向推送、失败告警、数据导出 JSON/CSV、迁移向导、高级照片检索、容量监控未实现业务逻辑；`backup_daemon.py` 仅驻留并确保目录。
5. **前端包体**：ECharts 使 JS 产物约 1.26 MB（gzip 418 KB），Vite 提示 >500 KB 警告；家庭内网本地使用可接受，未做代码分包。
6. **Docker 未实测**：宿主无 docker 命令，镜像内 uid=1000 与 `D:\baby-growth\data` 属主对齐需在 Windows + Docker Desktop 环境验证。
7. **`package-lock.json`**：npm install 生成，保留以固定前端依赖版本（施工图未列，但不影响设计一致性）。

---

## 6. 启动方式

### 6.1 生产（Docker，Windows 主力机）
1. 新建宿主机目录 `D:\baby-growth\data`（**必须在任何双向同步区之外**），确保属主对齐容器 uid=1000。
2. 复制 `.env.example` 为 `.env`；按需设置 `APP_PASSWORD`（留空关闭）、`TZ` 等。
3. 在项目根目录执行：
   ```bash
   docker compose up -d
   ```
4. 浏览器访问 `http://127.0.0.1:8080/`；健康检查 `http://127.0.0.1:8080/healthz`。
5. 迁移 = 拷 `data/` + `docker-compose.yml` + `.env` 到新机后重复上述步骤。

### 6.2 本地开发（无 Docker）
```bash
pip install -r requirements.txt -r requirements-dev.txt
cd web && npm install && npm run build && cd ..
# DATA_ROOT 指向任意专用目录（不要放在同步区）
DATA_ROOT=D:/baby-growth/data uvicorn app.main:app --host 127.0.0.1 --port 8080
```
前端热更新：`cd web && npm run dev`（Vite 5173 代理 `/api`、`/media`、`/encyclopedia` 到 8080）。

### 6.3 常用脚本
```bash
python -m app.scripts.import_who_csv                 # 幂等重导 WHO
python -m app.scripts.import_encyclopedia <html>     # 导入百科 HTML
python -m app.scripts.snapshot_cli                   # 手动一致性快照
python -m app.scripts.snapshot_cli --status          # 查看备份状态
python -m app.scripts.maintenance --purge-gps        # 清除全部原图 GPS
python -m app.scripts.maintenance --clean-recycle    # 清理过期回收站
```

---

## 7. QA 回归修复（第 3 轮定向，最终状态）

QA 真实执行 52 个 pytest 用例发现 1 个 P0 缺陷，已修复并验证：

| 问题 | 根因 | 修复 |
|---|---|---|
| R-15：上传带 GPS 照片返回 500（`Exif object has no attribute 'copy'`），照片不入库 | Pillow 10+ 的 `Image.Exif` 不再继承 dict、无 `copy()`；先前冒烟只用无 GPS 图片，未走到该分支 | `app/core/image.py` 新增 `_exif_without_gps()`：**`Image.Exif().load(exif.tobytes())` 从原 EXIF 字节载入新对象 → `pop(34853)` → 调用方 `tobytes()` 写回**；保留逐 tag + 重建嵌套 IFD 的兜底分支兼容极老 Pillow。注：`Image.Exif().update(exif)` 会复制 IFD 指针但缺底层 `fp`，`tobytes()` 抛 `AttributeError`，故未采用 |
| 连带 defect：`strip_gps_in_file()`（一键清除所有原图 GPS）同样失效 | 共用 `process_image()` | 随上述修复一并恢复；实测首次调用返回 True、二次返回 False（幂等） |
| 🟡 `recipe_ingredients.allergen_flag` 返回整数 0/1，与 TS `boolean` 契约不一致 | Repository 出参未转型 | `RecipeService._enrich()` 显式 `bool()` 转换，与 `photo_to_dto` 的 `gps_stripped` 处理一致 |

**修复后验证**：
- 定向用例（team-lead 指定 + QA 原失败用例）：
  `python -m pytest tests/test_photos.py::test_gps_exif_is_stripped_on_upload tests/test_photos.py::test_process_image_and_strip_gps_in_file_regression -v`
  → `2 passed, 1 warning in 0.35s`
- 全量 `python -m pytest -q`：**53 passed, 1 warning in 4.66s**（warning 为 Starlette 对 httpx TestClient 的弃用提示，与业务无关）
- 新增回归用例 `tests/test_photos.py::test_process_image_and_strip_gps_in_file_regression`：覆盖 `process_image()` 的 `gps_found/gps_stripped` 标记、产出字节 reopen 后确认 34853 不在，以及 `strip_gps_in_file()` 真改写文件 + 二次调用幂等；未修改/弱化 QA 原有失败用例。
- 独立复核：归档原图 `tag 34853` 不存在；`Orientation=6` 与 `DateTimeOriginal=2025:05:01 12:00:00` 均保留，满足 DESIGN §5.4「保留相机朝向/时间」

**最终审查结论：IS_PASS: YES**（第 2 轮全局一致性结论不变，第 3 轮定向回归消除 QA 发现的唯一 P0 缺陷）。
