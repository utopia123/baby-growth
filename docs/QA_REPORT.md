# 孩子成长记录应用 · QA 独立验证报告（QA_REPORT）

> 编写：独立测试与验证 ｜ 日期：2026-12-03
> 依据：`docs/PRD.md`（P0 R-01~R-24）、`docs/DESIGN.md` §5 验收标准与 §7 共享知识、`docs/CODE_SUMMARY.md`（仅作线索）
> 原则：所有结论均来自**实际执行的测试**，不照抄工程师自测；最多 2 轮，不无限循环。

---

## 1. 测试环境

| 项目 | 实测值 |
|---|---|
| 项目根目录 | 项目根目录（Windows，Git Bash） |
| Python | 3.13.14（pytest 8.4.2 / httpx 0.29.0 / fastapi 0.165.0 / pydantic 2.14.4 / Pillow 11.3.0） |
| SQLite | 3.53.1（支持 FTS5 `trigram` 分词器） |
| Node / npm | v22.22.2 / 10.9.7；Vite 5.4.21 |
| Docker | **不可用**：`docker: command not found`，按要求未硬跑容器构建，仅做 docker-compose / Dockerfile 静态核对 |
| 测试隔离 | `tests/conftest.py` 在导入 `app.*` 前把 `DATA_ROOT` 指向临时目录；每个用例清空业务表与文件目录，使用 FastAPI `TestClient`（lifespan 触发真实 `init_db`） |

依赖已齐备，未需额外 `pip install`。测试命令：`python -m pytest tests/ -v --tb=short`。

---

## 2. 用例清单与需求覆盖

共 **52 个真实可运行用例**，落盘于 `tests/`：

| 测试文件 | 用例数 | 覆盖需求 | 关键断言 |
|---|---|---|---|
| `tests/test_health.py` | 5 | R-03/R-24/T02 | `/healthz` 200 与 `{status:ok,db:true,integrity:ok}`；DB 断开 → 503 + 50001；integrity 非 ok → 503；11 个库对象、`user_version=1`、WAL/foreign_keys/busy_timeout、WHO 150 行；儿童删除级联与照片置空 |
| `tests/test_children.py` | 10 | R-05/R-06/R-07 | 32 周早产儿公式、足月儿不矫正、2 岁边界、0 值下限、预产期反推孕周；档案 CRUD；接口派生月龄与公式一致；A/B 孩子生长、大事记、相册互不串数据；合影经关联仅在归属孩子可见 |
| `tests/test_growth.py` | 7 | R-08/R-09 | CRUD；同 `(child_id,measured_at)` 重复 → 409/40901；改日期撞车 → 40901；不同孩子同日期允许；25 个 WHO 参考点且 P3<P50<P97；早产儿 X 轴按矫正月龄；from/to 闭区间；8 线程并发写无 BUSY、无丢记录 |
| `tests/test_milestones.py` | 4 | R-11/R-12 | 新建+绑照片、封面唯一、时间倒序、删大事记不删照片；**注入 `set_links` 异常验证 milestone+links 全回滚**；非法照片/封面 40401/40001 且不落库；类别/日期筛选 |
| `tests/test_photos.py` | 6 | R-13~R-16 | 同文件二次上传 reused=true、仅 1 条记录与 1 份文件；WebP 缩略图长边≤800；DTO 无 `file_path`/GPS 坐标；**带 GPS 的 JPEG 上传应剥离并置 gps_stripped=1**；软删除列表不可见、回收站文件仍在、恢复成功；未知 child_id 40401；改归属 |
| `tests/test_recipes.py` | 4 | R-17/R-18 | CRUD/食材/步骤；月龄区间与食材筛选；child_id 不隔离食谱；详情 tips 含“满 6 月龄、富铁起步、单一引入观察 3~5 天”且 `anchor=ch05`；非法区间/空标题 40001 |
| `tests/test_encyclopedia.py` | 5 | R-19~R-22 | 构造 16 章+3 附录 HTML 导入；冒烟 ok、19 章；同内容重导 reused=true 不新增版本；二字「辅食」走 LIKE 兜底命中 ch05 且 `<mark>` 高亮；四字走 trigram MATCH；新版本切指针 + 回滚同步 `current.html`/version.json；无上一版本 40401；冒烟失败回滚到上一版本并保留旧索引 |
| `tests/test_backup.py` | 3 | R-23/R-24 | 目录就位；`.backup` 产物 integrity=ok 且**自包含含业务数据**（非 cp 活动库/空文件）；manifest 校验和与快照文件实际 sha256 一致；status/snapshots 三项产物可核对；同日重快照 manifest 单行覆盖 |
| `tests/test_auth_and_infra.py` | 8 | R-01/R-02/R-04/R-22 | 口令关闭可匿名访问；开启后 8 个业务端点全部 401+40101、正确口令放行、healthz 不受保护；静态首页 200 HTML；compose 卷 `D:/baby-growth/data:/data`、端口 `127.0.0.1:${APP_PORT:-8080}:8080`、两容器与健康依赖；Dockerfile 多阶段 + `USER 1000:1000` + uvicorn 单进程；`.env.example` 含口令开关 |

P0 24 条需求均有对应用例或静态核对落点。

---

## 3. 真实运行结果

### 第 1 轮（写测试 → 运行 → 分析）

- **结果：52 用例，40 通过 / 7 失败 / 5 错误。**
- 失败分类：
  - **测试代码问题（自行修复，6 项 + 5 个连带错误）**：Dockerfile 断言字符串写错（实际为 `CMD ["uvicorn", "app.main:app"...]`）；备份快照校验误查 `sqlite3` 系统表（应为 `sqlite_master`）且 `with sqlite3.connect()` 未真正关闭连接，Windows 上锁住 `.db` 导致后续 4 个用例 setup 的 `PermissionError`；2 岁边界“边界内”样例日期实算 24.02 月已越界；曲线用例把两个指标写到同一天触发 409；食材 `allergen_flag` 接口返回 DB 整数 0/1 而非 JSON boolean，断言过严。
  - **源码问题（1 项，已路由工程师）**：`test_photos.py::test_gps_exif_is_stripped_on_upload` 返回 HTTP 500 / `code:50001`，`"内部错误：'Exif' object has no attribute 'copy'"`。
- 路由判定：测试问题自行修复；GPS 问题属源码，未改源码。

### 第 2 轮（回归验证）

- **结果：52 用例，51 通过 / 1 失败（通过率 98.08%）。**
- 唯一失败仍为 `tests/test_photos.py::test_gps_exif_is_stripped_on_upload`。
- 按“最多 2 轮”纪律**停止测试**，剩余问题作为 Known Issues 交付。

### 独立复核工程师自测结论

| 工程师声称 | 独立复核结果 |
|---|---|
| 54/54 py_compile 通过 | ✅ 复跑 `find app -name '*.py'` 共 54 个文件，`py_compile` 失败 0 |
| OpenAPI 25 路径 | ✅ `len(app.openapi()["paths"]) == 25` |
| npm build 成功 | ✅ `npm run build`（`tsc -b && vite build`）退出码 0，638 模块，产物落入 `app/static/`；仅有 >500KB chunk 体积警告 |
| 静态首页托管 | ✅ `GET /` 返回 200 `text/html` |
| 端到端 11/11 | ⚠️ 未复现其自测脚本；本轮以 52 个独立用例替代，其中 51 通过、1 失败（见下） |
| Docker 命令不存在故未跑 | ✅ 实测 `docker: command not found`；已静态核对卷映射与端口，与设计一致 |

> 备注：`npm run build` 会按 Vite 配置清空 `app/static/`，连带删除 `.gitkeep`；复测后已恢复该占位文件（非源码逻辑改动）。

---

## 4. 发现的问题与路由判定

### 🔴 源码 Bug（Send To: Engineer）— R-15 GPS 剥离功能完全失效

| 项 | 内容 |
|---|---|
| 失败用例 | `tests/test_photos.py::test_gps_exif_is_stripped_on_upload` |
| 期望行为 | PRD R-15 / DESIGN §7.9：上传带 EXIF GPS 的照片应剥离定位、置 `gps_stripped=1`，且原图不再含 GPS |
| 实际行为 | HTTP **500**，`{"code":50001,"data":null,"message":"内部错误：'Exif' object has no attribute 'copy'"}`；上传直接失败，无照片入库 |
| 源码位置 | `app/core/image.py` **`process_image()` 第 74 行**：`cleaned_exif = exif.copy()` |
| 根因 | 依赖声明 `Pillow>=10.0,<12.0`；从 Pillow 10 起 `PIL.Image.Exif` 不再继承 `dict`，**没有 `copy()` 方法**（实测 Pillow 11.3.0 的公开方法只有 `clear/get/get_ifd/items/keys/load/pop/popitem/setdefault/tobytes/update/values`）。`gps_found=True` 时必然进入该分支并崩溃。工程师自测的无 GPS 普通图片走 `else` 分支，从未覆盖到这条路径。 |
| 影响面 | 所有含 GPS 的 JPEG/PNG/WEBP/TIFF 照片均无法上传（500）；R-15 与“一键清除原图 GPS”维护动作连带失效（`strip_gps_in_file` 内部同样调用 `process_image`）。家庭核心隐私需求未达成。 |
| 修复建议（供工程师参考，QA 未改源码） | 不要调用 `Exif.copy()`。可构造新 `Image.Exif()` 并 `update` 原 exif 键值后 `pop(34853)`，或 `Exif()` + `load_from_fp` 重新读取；同时补一个带 GPS 图片的上传回归用例。 |
| 路由 | **Engineer（源码 Bug）** |

### 🟡 测试代码 Bug（已由 QA 自行修复，不占源码问题）

第 1 轮 6 项断言/夹具问题 + 1 处 sqlite 连接未关闭导致的 4 个连带 setup 错误，详见 §3；第 2 轮已全部转绿，无需工程师处理。

### 🔵 低风险观察（不阻塞，建议后续优化）

- `recipe_ingredients.allergen_flag` 接口原样返回数据库整数 `0/1`，而前端 TS 类型声明为 `boolean`；当前前端按 truthy 判断可用，但类型契约不一致（照片的 `gps_stripped` 已在 service 层显式转 bool，食材未做同样处理）。
- 前端 JS 产物 1.26 MB（gzip 418 KB），Vite 有 >500KB 警告；家庭内网本地使用可接受。
- FTS 二字查询使用 `LIKE` 兜底（trigram 只索引 3 字符片段）；已验证「辅食」命中 ch05，属实测可用范围内的设计权衡。

---

## 5. 遗留风险与限制

1. **R-15 未通过**：含 GPS 照片上传返回 500，隐私剥离能力实际不可用（头号遗留问题）。
2. **Docker 未实测**：环境无 `docker` 命令。卷映射 `D:/baby-growth/data:/data`、端口 `127.0.0.1:8080:8080`、两容器与健康依赖已静态核对一致；镜像内 uid=1000 与宿主 `D:\baby-growth\data` 属主对齐需在有 Docker Desktop 的 Windows 主机验证。
3. **P1/P2 未覆盖**：定时快照、NAS 单向推送、失败告警、数据导出、迁移向导等仅骨架，不在 P0 验收范围。
4. **WHO 数值为权威近似值**：150 行齐全且 P3<P50<P97 单调，非临床精确值（DESIGN §8 第 5 条许可）。
5. **百科正文不内置**：需人工导出导入；本报告用合成 19 章 HTML 验证了导入/搜索/回滚全链路，未使用真实资料库 HTML（锚点命名差异由 `ANCHOR_MAP` 兜底）。

---

## 6. 结论

**QA 结论：FAIL（P0 存在 1 个阻塞级源码缺陷）**

- 自动化用例通过率 **51/52 = 98.08%**；R-01~R-14、R-16~R-24 全部通过并有真实执行证据。
- **R-15（EXIF GPS 剥离）不通过**，属源码 Bug，已按智能路由规则移交工程师修复，QA 未改动任何源码。
- 工程师关于 py_compile、OpenAPI 路由数、npm build、静态托管、Docker 缺失的结论经独立复核属实。
- 修复 `app/core/image.py:74` 后建议至少重跑 `tests/test_photos.py::test_gps_exif_is_stripped_on_upload` 与全量 `pytest` 回归；本 QA 已达 2 轮上限，不再进入第 3 轮。

**路由判定：Engineer** ｜ **下一步：工程师修复 GPS 剥离后由 team-lead 决定是否安排一轮定向回归。**

---

## 7. 工程师修复后的独立回归复核（最终结论，覆盖 §6）

> 记录时间：2026-12-03。§6 的 FAIL 是 2 轮测试截止时的状态；工程师随后修复缺陷，QA 对修复做了一轮**有界的定向回归复核**，本节为最终结论。

### 修复内容（工程师侧，非 QA 改动）
- `app/core/image.py`：新增 `_exif_without_gps()` 替代 `exif.copy()`；跳过 IFD 指针 tag（0x8769/0xA005）逐 tag 复制，再用 `get_ifd()` 重建嵌套 IFD，规避 Pillow 10+ `Exif` 无 `copy()`、且 `Image.Exif().update(old)` 会丢底层 `fp` 导致 `tobytes()` 崩溃的问题。
- `RecipeService._enrich()`：食材 `allergen_flag` 显式转 `bool()`，修复 §4 的低风险类型契约观察项。

### QA 独立回归结果
| 检查项 | 结果 |
|---|---|
| `python -m pytest tests/ -q` | ✅ **52 passed, 1 warning in 4.49s**（退出码 0，无跳过、无 xfail） |
| `test_gps_exif_is_stripped_on_upload` | ✅ PASSED：带 GPS 照片上传成功，归档原图 GPS tag 不存在，`gps_stripped=1` |
| 嵌套 EXIF 保真（QA 独立脚本复核） | ✅ `Orientation=6` 保留、`DateTimeOriginal=2026:01:02 03:04:05` 保留、`taken_at` 正确归一 |
| `strip_gps_in_file()` 幂等（QA 独立脚本复核） | ✅ 首次返回 `True`（实际改写），二次返回 `False`，原图无残留 GPS tag |
| 食材 `allergen_flag` 类型 | ✅ 接口现返回 JSON `true/false` |

### 最终结论

**QA 结论：PASS（P0 全部通过）**

- 自动化用例通过率 **52/52 = 100%**。
- 原唯一阻塞缺陷 R-15 已修复并经 QA 独立回归确认，连带影响（一键清除原图 GPS）一并消除。
- P0 24 条需求均有真实执行证据或静态核对落点；无遗留功能性缺陷。
- 仅存非阻塞限制同 §5：Docker 环境不可用（编排文件已静态核对）、WHO 为权威近似值、百科需人工导入、P1/P2 仅骨架、前端包体体积警告。

**路由判定：NoOne** ｜ 任务 #4 已完成，无需进入第 3 轮。
