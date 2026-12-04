# 孩子成长记录应用

Docker 化的家庭成长记录应用：成长曲线、大事记时间线、照片管理、食谱管理，以及离线育儿百科。SQLite 单文件 + 文件系统存储，拷一个数据目录即可完成备份与迁移。

## ⚠️ 启动前必读

**数据目录必须放在任何双向同步区之外**（Syncthing、网盘、iCloud 等）。

SQLite 的 `*.db / -wal / -shm` 绝不能参与双向同步，否则数据库必坏。本项目把全部状态集中在一个数据目录，因此只要盯住这个目录即可完成备份与迁移。

> 如果你用 Syncthing 之类做多设备同步，请把数据目录排除在同步范围外，备份改走单向推送（见「备份与恢复」）。

## 快速启动（Docker）

1. 准备一个宿主机数据目录，例如：
   - Windows：`D:/baby-growth/data`
   - Linux/macOS：`/srv/baby-growth/data`
2. 复制 `.env.example` 为 `.env`，把 `DATA_HOST_DIR` 指向上面的目录，按需设置 `APP_PASSWORD`（留空 = 关闭鉴权，仅内网绑定）。
3. 在项目根目录执行：
   ```bash
   docker compose up -d --build
   ```
4. 浏览器打开 `http://127.0.0.1:8080/`；健康检查 `http://127.0.0.1:8080/healthz`。

> 本项目尚未在 CI 中执行过 Docker 镜像构建，compose 与 Dockerfile 仅做过静态核对。首次启动请留意构建日志。

## 首次使用

1. 在「儿童档案」录入孩子信息（姓名、出生日期、性别、是否早产、出生孕周/预产期）。早产信息决定后续生长曲线是否按矫正月龄绘制。
2. 录入体重/身长/头围，进入「成长曲线」查看 WHO P3/P50/P97 参考带。
3. **育儿百科正文不随镜像分发**：需自行准备一份自包含的育儿百科 HTML（本项目不含任何第三方版权内容），在「设置 → 百科 → 导入新版本 HTML」导入；导入后可离线全文搜索与章节跳转。首次启动百科为空属正常。

## 备份与恢复

- 在「设置 → 备份」点「立即创建快照」，生成 `backups/db/daily/YYYYMMDD.db`、`integrity_check=ok` 状态与 `manifest.sha256` 三项产物。
- 快照使用 SQLite 在线备份 API，自动合并 WAL；**不要直接 cp 活动库文件**。
- 恢复：`docker compose down` → 取回快照并校验 → 覆盖 `data/db/growth.db`、删除残留 `-wal/-shm` → `docker compose up -d` → 核对记录数。
- 迁移到新机：拷 `data/` + `docker-compose.yml` + `.env`，在新机 `up -d`，不依赖旧机任何状态。

## 本地开发（无 Docker）

```bash
pip install -r requirements.txt -r requirements-dev.txt
cd web && npm install && npm run build && cd ..
DATA_ROOT=./data uvicorn app.main:app --host 127.0.0.1 --port 8080
```

前端热更新：`cd web && npm run dev`（Vite 5173 代理 `/api`、`/media`、`/encyclopedia` 到 8080）。

## 常用脚本

```bash
python -m app.scripts.import_who_csv                 # 幂等重导 WHO 参考数据
python -m app.scripts.import_encyclopedia <html>     # 导入百科 HTML
python -m app.scripts.snapshot_cli                   # 手动一致性快照
python -m app.scripts.snapshot_cli --status          # 查看备份状态
```

## 测试

```bash
python -m pytest tests/ -q    # 53 用例，全通过
```

## 文档

| 文档 | 内容 |
|---|---|
| `docs/PRD.md` | 产品需求，P0 共 24 条 |
| `docs/DESIGN.md` | 施工图：文件清单、DDL、接口、时序图、任务分解、共享约定 |
| `docs/CODE_SUMMARY.md` | 代码摘要、一致性审查、自测结果、已知限制 |
| `docs/QA_REPORT.md` | 独立测试报告，最终结论 PASS（52/52） |
| `../成长记录应用-架构方案.md` | 原始架构方案与取舍理由 |

## 已知限制

- 定时快照、NAS 单向推送、失败告警、数据导出、迁移向导为 P1/P2 **骨架**，尚未实现业务逻辑。
- WHO 参考数据为权威近似值（150 行，保证 P3<P50<P97 单调），可替换 `seeds/who/who_reference.csv` 后重导。
- 百科二字搜索（如「辅食」）走 LIKE 兜底（FTS5 trigram 只索引 3 字符），离线可用。
- 前端 JS 产物约 1.26MB（gzip 418KB），内网使用可接受。
- 育儿内容为家庭参考，**不能替代医生面诊**。
