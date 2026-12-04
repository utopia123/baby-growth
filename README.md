<div align="center">
  <img src="assets/logo/logo.svg" width="110" alt="孩子成长记录">
  <h1>孩子成长记录</h1>
  <p>自托管的家庭成长档案：体重身长头围变成看得懂的曲线，里程碑和照片连成时间线，辅食食谱随手可查，还带一份能离线检索的育儿百科。</p>
  <p>
    <img alt="license" src="https://img.shields.io/badge/license-MIT-e2543a">
    <img alt="python" src="https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white">
    <img alt="docker" src="https://img.shields.io/badge/docker%20compose-ready-2496ED?logo=docker&logoColor=white">
    <img alt="react" src="https://img.shields.io/badge/react-18-61DAFB?logo=react&logoColor=white">
    <img alt="sqlite" src="https://img.shields.io/badge/sqlite-WAL%20%2B%20FTS5-003B57?logo=sqlite&logoColor=white">
    <img alt="ai" src="https://img.shields.io/badge/built%20with-AI-8A63D2">
  </p>
</div>

全部数据就是一个目录：一个 SQLite 文件加一堆图片。**备份 = 打包这个目录，迁移 = 把它拷走**，不依赖任何云服务和外部数据库。

---

## ✨ 功能

| | 功能 | 说明 |
|---|---|---|
| 📈 | **成长曲线** | 记录体重 / 身长 / 头围，按 WHO 标准绘制 P3 / P50 / P97 参考带；早产儿自动按矫正月龄对照到 2 岁 |
| 🕒 | **大事记时间线** | 按时间倒序记录里程碑，可关联照片并指定封面，倒序浏览一目了然 |
| 🖼️ | **照片管理** | 上传自动去重（sha256 秒传）、生成 WebP 缩略图、**剥离 EXIF 里的 GPS 定位**；删除先进回收站，不销毁原图 |
| 🍲 | **食谱管理** | 按适用月龄筛选，食材标注过敏原，详情页固定提示辅食添加原则 |
| 📖 | **育儿百科** | 导入单文件 HTML 后内嵌，支持全文搜索与章节锚点跳转，**完全离线** |
| 👨‍👩‍👧 | **多孩支持** | 所有数据按 `child_id` 隔离，一个实例可以记录多个孩子 |
| 💾 | **一致性备份** | 走 SQLite 在线备份 API 生成快照，附 `integrity_check` 与 sha256 清单，杜绝热拷贝撕页 |

## 🧱 技术栈

| 层 | 选型 |
|---|---|
| 后端 | Python 3.11+ · FastAPI，单进程同时提供 API 与前端静态文件 |
| 数据库 | SQLite（WAL 模式）+ FTS5 全文检索 |
| 前端 | React 18 · Vite · TypeScript · ECharts |
| 图片 | Pillow（缩略图、EXIF 解析、GPS 剥离） |
| 部署 | Docker Compose：应用容器 + 备份容器 |

## 🚀 快速开始

需要 Docker 与 Docker Compose v2。

```bash
git clone https://github.com/utopia123/baby-growth.git
cd baby-growth

cp .env.example .env      # 按需修改，见下方「配置项」
docker compose up -d --build
```

启动后打开 `http://<宿主机地址>:8080`：

- 本机运行 → `http://127.0.0.1:8080`
- NAS / 服务器 → `http://<局域网 IP>:8080`（需把 `APP_BIND` 设为 `0.0.0.0`）

首次进入请先在「儿童档案」录入孩子信息，再录入第一条生长记录。

## 🐳 部署到 NAS

群晖、威联通、绿联等支持 Docker 的 NAS 都能直接跑。以数据目录 `/volume1/docker/baby-growth/data` 为例：

1. 在 NAS 上建好数据目录，例如 `/volume1/docker/baby-growth/data`。
2. 编辑 `.env`：

   ```dotenv
   DATA_HOST_DIR=/volume1/docker/baby-growth/data
   APP_BIND=0.0.0.0
   APP_PORT=8080
   APP_PASSWORD=换成一个你自己的口令
   ```

3. 把项目放进 NAS（`git clone` 或文件管理上传），进入目录执行 `docker compose up -d --build`。
4. 手机或电脑访问 `http://<NAS 的局域网 IP>:8080`。

> `APP_BIND=0.0.0.0` 表示监听所有网卡，局域网内设备都能访问。
> **不要把端口直接映射到公网**；确实需要外网访问，请走反向代理并设置 `APP_PASSWORD`。

## 🧩 容器编排（docker-compose.yml）

仓库里已经有这个文件，完整内容如下，方便直接复制：

```yaml
services:
  app:
    build: .
    image: baby-growth:local
    container_name: baby-growth-app
    restart: unless-stopped
    ports:
      - "${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8080"
    environment:
      TZ: ${TZ:-Asia/Shanghai}
      DATA_ROOT: /data
      APP_PORT: "8080"
      APP_PASSWORD: ${APP_PASSWORD:-}
      BACKUP_CRON_ENABLED: ${BACKUP_CRON_ENABLED:-false}
      RETENTION_DAILY: ${RETENTION_DAILY:-7}
      RETENTION_WEEKLY: ${RETENTION_WEEKLY:-4}
      RETENTION_MONTHLY: ${RETENTION_MONTHLY:-12}
    volumes:
      - "${DATA_HOST_DIR:-./data}:/data"
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=3).read()"]
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 20s

  backup:
    build: .
    image: baby-growth:local
    container_name: baby-growth-backup
    restart: unless-stopped
    command: ["python", "-m", "app.scripts.backup_daemon"]
    environment:
      TZ: ${TZ:-Asia/Shanghai}
      DATA_ROOT: /data
      APP_PORT: "8080"
      APP_PASSWORD: ""
      BACKUP_CRON_ENABLED: ${BACKUP_CRON_ENABLED:-false}
      RETENTION_DAILY: ${RETENTION_DAILY:-7}
      RETENTION_WEEKLY: ${RETENTION_WEEKLY:-4}
      RETENTION_MONTHLY: ${RETENTION_MONTHLY:-12}
    volumes:
      - "${DATA_HOST_DIR:-./data}:/data"
    depends_on:
      app:
        condition: service_healthy
```

> 🔴 **`DATA_HOST_DIR` 不要指向网盘 / Syncthing 这类双向同步目录。** SQLite 的 `*.db` 与 `-wal` / `-shm` 被双向同步会直接损坏数据库。需要多设备备份，请用快照做单向推送。

## ⚙️ 配置项

配置全部走 `.env`（容器内数据根固定为 `/data`）：

| 变量 | 默认值 | 说明 |
|---|---|---|
| `DATA_HOST_DIR` | `./data` | 宿主机数据目录，建议写绝对路径 |
| `APP_BIND` | `127.0.0.1` | 监听地址。改 `0.0.0.0` 才允许局域网其他设备访问（NAS 必改） |
| `APP_PORT` | `8080` | 宿主机映射端口 |
| `APP_PASSWORD` | 空 | 单一口令。留空即关闭鉴权，只适合纯内网 |
| `TZ` | `Asia/Shanghai` | 容器时区 |
| `BACKUP_CRON_ENABLED` | `false` | 是否开启定时快照守护进程 |
| `RETENTION_DAILY` | `7` | 日快照保留份数 |
| `RETENTION_WEEKLY` | `4` | 周快照保留份数 |
| `RETENTION_MONTHLY` | `12` | 月快照保留份数 |

## 💾 备份 · 恢复 · 迁移

**备份**：进入「设置 → 备份」，点「立即创建快照」。会生成三样东西：

- `backups/db/daily/YYYYMMDD.db` —— 一致性快照，单文件自包含
- `integrity_check` 结果 —— 必须是 `ok` 才计入有效备份
- `manifest.sha256` —— 校验清单

⚠️ **不要直接 `cp` 正在使用的数据库文件**：WAL 模式下未合并的事务会丢，运气差还会拷到撕裂页。

**恢复**：

```bash
docker compose down
# 取回快照 → 校验 → 覆盖 data/db/growth.db → 删掉残留的 -wal / -shm
docker compose up -d
```

**迁移**：把 `data/` 目录 + `docker-compose.yml` + `.env` 拷到新机器，`docker compose up -d` 即可，不依赖旧环境。

## 📖 育儿百科

仓库**不包含任何第三方百科正文**（版权原因）。请自行准备一份自包含的 HTML 文件，然后：

- 界面操作：「设置 → 百科 → 导入新版本 HTML」
- 或命令行：

```bash
python -m app.scripts.import_encyclopedia /path/to/encyclopedia.html
```

导入时会切分章节、重建全文索引，并做一次冒烟检查（搜「辅食」应命中第 5 章）。重复导入同一文件是幂等的，新版可回滚。

> 百科内容仅供家庭参考，不能替代医生面诊。导入前请自行确认内容来源与使用许可。

## 🛠️ 本地开发

```bash
pip install -r requirements.txt -r requirements-dev.txt
cd web && npm install && npm run build && cd ..

DATA_ROOT=./data uvicorn app.main:app --host 127.0.0.1 --port 8080
```

前端热更新：`cd web && npm run dev`（Vite 会把 `/api`、`/media`、`/encyclopedia` 代理到 8080）。

## 🧰 常用命令

```bash
python -m app.scripts.import_who_csv              # 重新导入 WHO 参考数据（幂等）
python -m app.scripts.import_encyclopedia <html>  # 导入育儿百科 HTML
python -m app.scripts.snapshot_cli                # 手动创建一致性快照
python -m app.scripts.snapshot_cli --status       # 查看备份状态
```

## 🧪 测试

```bash
python -m pytest tests/ -q
```

## 📁 目录结构

```
.
├── app/                    # 后端：API / 服务 / 仓储 / SQLite / 脚本
│   ├── api/                #   路由层
│   ├── services/           #   业务逻辑
│   ├── repositories/       #   数据访问
│   ├── db/                 #   连接、建表、迁移
│   ├── core/               #   日期、图片、哈希、WHO 等工具
│   └── scripts/            #   导入与备份脚本
├── web/                    # 前端：React + Vite
├── seeds/                  # WHO 参考数据、百科提示文案
├── tests/                  # pytest 用例
├── assets/logo/            # 图标源文件
├── data/                   # 运行时目录模板（真实数据在 DATA_HOST_DIR）
├── docker-compose.yml
└── Dockerfile
```

## ⚠️ 已知限制

- 定时快照、失败告警、数据导出向导目前只有骨架，未实现完整业务逻辑。
- WHO 参考数据是权威近似值（150 行，保证 P3 < P50 < P97 单调），可替换 `seeds/who/who_reference.csv` 后重新导入。
- 两字关键词（如「辅食」）走 LIKE 兜底 —— FTS5 trigram 只索引 3 字符以上片段；检索仍完全离线。
- 前端产物约 1.26 MB（gzip 约 418 KB），内网使用足够，公网慢网需自行加缓存。
- 镜像构建尚未接入 CI，首次 `docker compose up --build` 请留意构建日志。

## 🤖 关于本项目

本项目的代码、测试与文档由 **AI 辅助构建**，经人工审阅后发布。使用前请自行评估适用性。

涉及儿童健康的功能（生长曲线解读、育儿百科内容）**仅作参考，不能替代专业医疗建议**。任何异常请以儿科医生面诊结论为准。

## 📄 许可证

[MIT](LICENSE)
