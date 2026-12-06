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

cp .env.example .env      # 至少改 DATA_HOST_DIR 与 APP_BIND，见「第 2 步」
docker compose up -d --build
```

启动后打开 `http://<宿主机地址>:8080`：

- 本机运行 → `http://127.0.0.1:8080`
- NAS / 服务器 → `http://<局域网 IP>:8080`（需把 `APP_BIND` 设为 `0.0.0.0`）

首次进入请先在「儿童档案」录入孩子信息，再录入第一条生长记录。

想一次部署到位、少踩坑，看下面的详细指南。

## 📦 详细部署指南

### 第 0 步 · 环境检查

| 检查项 | 命令 | 通过标准 |
|---|---|---|
| Docker 已安装 | `docker --version` | 输出 `Docker version 20.10` 或更高 |
| Compose v2 | `docker compose version` | 有输出。**是 `docker compose`（空格），不是老的 `docker-compose`（连字符）** |
| 守护进程在跑 | `docker info` | 不报 `Cannot connect to the Docker daemon` |
| 端口空闲 | Windows `netstat -ano \| findstr :8080`<br>Linux `ss -lntp \| grep 8080` | 无输出。被占用就改 `APP_PORT` |
| 磁盘够用 | `docker system df` | ≥ 2 GB（镜像约 600 MB，另加数据与照片） |

架构不用操心：`python:3.11-slim` 与 `node:20-alpine` 都有 amd64 / arm64 两套，群晖、绿联的 ARM 机型也能直接构建。

### 第 1 步 · 准备数据目录

所有状态——数据库、原图、缩略图、回收站、快照——都落在这一个目录里，**它是唯一需要备份的东西**。

**选位置的两条硬规则：**

1. **不要放进双向同步目录**（Syncthing、OneDrive、iCloud、坚果云、NAS 同步文件夹）。SQLite 的 `*.db` 与 `-wal` / `-shm` 一旦被双向同步就会损坏数据库——这不是概率问题。
2. **目录必须能被 uid 1000 写入**。镜像以 `1000:1000` 非 root 身份运行，NAS 上常见的 `root:root` 目录会让容器反复重启。

| 平台 | 建议路径 |
|---|---|
| Windows | `D:\baby-growth\data` |
| 群晖 DSM | `/volume1/docker/baby-growth/data` |
| 绿联 UGOS | `/volume1/docker/baby-growth/data` |
| 威联通 QTS | `/share/Container/baby-growth/data` |
| 通用 Linux | `/srv/baby-growth/data` |

创建并授权：

```bash
# Linux / NAS（SSH 登录后执行）
sudo mkdir -p /volume1/docker/baby-growth/data
sudo chown -R 1000:1000 /volume1/docker/baby-growth/data
```

```powershell
# Windows（Docker Desktop 用 WSL2 后端，通常不需要额外授权）
New-Item -ItemType Directory -Force -Path D:\baby-growth\data
```

### 第 2 步 · 写 `.env`

```bash
cp .env.example .env
```

完整内容：

```dotenv
TZ=Asia/Shanghai
DATA_HOST_DIR=D:/baby-growth/data
APP_BIND=127.0.0.1
APP_PORT=8080
APP_PASSWORD=
BACKUP_CRON_ENABLED=false
RETENTION_DAILY=7
RETENTION_WEEKLY=4
RETENTION_MONTHLY=12
```

**必须改的三项：**

| 变量 | 改成什么 | 不改的后果 |
|---|---|---|
| `DATA_HOST_DIR` | 第 1 步建好的**绝对路径** | 数据落进项目内 `./data`，一次 `git clean` 全没 |
| `APP_BIND` | 要给手机 / 平板用就写 `0.0.0.0` | 只有宿主机自己能打开，手机连不上 |
| `APP_PASSWORD` | 局域网里不止你一个人时，设一个 | 任何能连到这个端口的人都能读写全部数据 |

生成一个随机口令：

```bash
python -c "import secrets; print(secrets.token_urlsafe(12))"
```

### 第 3 步 · 构建并启动

```bash
docker compose up -d --build
```

首次构建要装 npm 与 pip 依赖，**3–8 分钟属正常**（ARM 机型更慢）。想看实时进度就去掉 `-d`。

启动顺序里有两点容易误会：

- `app` 有 `healthcheck`，`start_period: 20s` 是留给进程起来的宽限，这段时间 `STATUS` 显示 `(health: starting)` 是对的
- `backup` 是 `depends_on: app: condition: service_healthy`，**必须等 app 健康才启动**。所以刚 `up` 完看到 backup 停在 `Created` 不是故障

### 第 4 步 · 验证部署

```bash
docker compose ps           # 两个容器都 running，app 的 STATUS 带 (healthy)
docker compose logs -f app  # 应看到 Uvicorn running on http://0.0.0.0:8080
curl http://127.0.0.1:8080/healthz
```

`/healthz` 正常返回：

```json
{"code":0,"message":"ok","data":{"status":"ok","db":true,"integrity":"ok"}}
```

返回 `503` 说明数据库不可用或完整性检查没过。先看 `docker compose logs app`，九成是第 1 步的目录权限问题。

再看数据目录，应该已经长出这些：

```
data/
├── db/growth.db                     # SQLite 主库
├── photos/{originals,thumbs,recycle}/
├── backups/{db,assets}/
└── encyclopedia/
```

### 第 5 步 · 首次使用

1. 浏览器打开 `http://<宿主机地址>:8080`
2. **「儿童档案」** → 新建，填昵称、性别、出生日期；早产儿填上孕周，之后曲线自动按矫正月龄计算
3. **「成长」** → 录入第一条身高 / 体重
4. **「设置 → 安全」** → 第 2 步设了 `APP_PASSWORD` 的话，在这里填一次并保存
5. **「设置 → 百科」** → 导入你自己的百科 HTML（见下文「育儿百科」）

> 口令存在浏览器 localStorage 里，**每个浏览器 / 设备都要各自填一次**。没填的话所有接口返回 `40101`，页面看起来像坏了。

## 🐳 各平台部署要点

| 平台 | 代码怎么放 | 数据目录 | 主要坑 |
|---|---|---|---|
| **Windows + Docker Desktop** | `git clone` 到任意盘 | `D:/baby-growth/data` | 项目别放在 OneDrive 同步目录里 |
| **群晖 DSM 7** | Container Manager → 项目 → 新建；或 SSH 到 `/volume1/docker/` 再 `git clone` | `/volume1/docker/baby-growth/data` | 目录属主是 `root`，必须 `chown 1000:1000`；防火墙要放行端口 |
| **绿联 UGOS** | 文件管理上传，或 SSH | `/volume1/docker/baby-growth/data` | 同上；非 `/volume1` 分区的路径要自己确认 |
| **威联通 QTS** | Container Station，或 SSH 到 `/share/Container/` | `/share/Container/baby-growth/data` | 共享文件夹默认属主不是 1000 |
| **通用 Linux** | `git clone` 到家目录 | `/srv/baby-growth/data` | 记得开 `ufw` / `firewalld` 端口 |

> **只用图形界面、不敲 `docker compose` 的 NAS**：把 compose 里两个服务分别建成两个容器，**镜像填同一个**（先构建一次），`backup` 容器把启动命令改成 `python -m app.scripts.backup_daemon`，卷映射与环境变量照 compose 抄。

> `APP_BIND=0.0.0.0` 表示监听所有网卡，局域网内设备都能访问。
> **不要把端口直接映射到公网**；确实需要外网访问，请走反向代理并设置 `APP_PASSWORD`。

## 🧩 容器编排（docker-compose.yml）

### 极简版（本机自用，7 行）

所有环境变量在代码里都有默认值，所以只要路径和端口，其余全可以省：

```yaml
services:
  app:
    build: .
    restart: unless-stopped
    ports:
      - "127.0.0.1:8080:8080"
    volumes:
      - ./data:/data
```

```bash
docker compose up -d --build
```

就这些。数据落在项目内 `./data`，只有本机能访问，备份走界面里的「立即创建快照」。

**什么时候该升级到下面的完整版：**

| 需求 | 极简版够不够 |
|---|---|
| 手机 / 平板访问 | ❌ 把 `127.0.0.1:8080:8080` 改成 `0.0.0.0:8080:8080` 即可 |
| 数据目录放到别的盘 | ❌ 把 `./data` 改成绝对路径即可 |
| 设访问口令 | ❌ 加一行 `environment: { APP_PASSWORD: xxx }` |
| 定时自动备份 | ❌ 需要 `backup` 容器（完整版里有） |
| 容器挂了自动重启 | ✅ 已有 `restart: unless-stopped` |

### 完整版（NAS / 需要备份与口令）

仓库里已经有这个文件，逐项都带注释，完整内容如下：

```yaml
# 孩子成长记录 · 容器编排
#
# 用法：
#   cp .env.example .env        # 至少改 DATA_HOST_DIR 与 APP_BIND
#   docker compose up -d --build
#
# 两条硬规则：
#   1. DATA_HOST_DIR 不要指向网盘 / Syncthing 等双向同步目录
#      —— SQLite 的 *.db 与 -wal / -shm 被双向同步会损坏数据库。
#   2. 容器以 uid 1000 运行，NAS 上的数据目录需要 chown 1000:1000，否则反复重启。

services:
  # ───────────────── 应用容器 ─────────────────
  # 单进程同时提供 API 与前端页面，镜像内含已编译好的 React 产物
  app:
    build: .                        # 用仓库根目录的 Dockerfile 构建（内含前端编译阶段）
    image: baby-growth:local        # 本地镜像名，backup 服务复用同一个镜像
    container_name: baby-growth-app
    restart: unless-stopped         # 开机自启；手动 stop 之后不再拉起
    ports:
      # 宿主机监听地址:端口 -> 容器内固定 8080
      # 127.0.0.1 只有本机能访问；NAS 要给局域网访问就改 0.0.0.0
      - "${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8080"
    environment:
      TZ: ${TZ:-Asia/Shanghai}        # 容器时区，影响所有时间显示与快照命名
      DATA_ROOT: /data                # 容器内数据根目录，不要改
      APP_PORT: "8080"                # 与上面 ports 的右侧保持一致
      APP_PASSWORD: ${APP_PASSWORD:-} # 留空 = 关闭鉴权；非空则接口需带 X-App-Password
      BACKUP_CRON_ENABLED: ${BACKUP_CRON_ENABLED:-false} # 是否开启定时快照守护
      RETENTION_DAILY: ${RETENTION_DAILY:-7}             # 日快照保留份数
      RETENTION_WEEKLY: ${RETENTION_WEEKLY:-4}           # 周快照保留份数
      RETENTION_MONTHLY: ${RETENTION_MONTHLY:-12}        # 月快照保留份数
    volumes:
      # 宿主机目录 -> 容器 /data，这是唯一需要备份的目录
      # 不要指向网盘 / 双向同步目录，原因见文件头
      - "${DATA_HOST_DIR:-./data}:/data"
    healthcheck:
      # 探活：请求 /healthz，该端点内部会做一次 PRAGMA integrity_check
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=3).read()"]
      interval: 30s       # 每 30 秒探一次
      timeout: 5s         # 单次超时 5 秒
      retries: 3          # 连续失败 3 次判定为 unhealthy
      start_period: 20s   # 启动宽限 20 秒，这段时间的失败不计入重试

  # ───────────────── 备份容器 ─────────────────
  # 与 app 共用同一个镜像，只把启动命令换成备份守护进程，不对外暴露端口
  backup:
    build: .                        # 与 app 相同的构建上下文，命中同一份镜像层
    image: baby-growth:local
    container_name: baby-growth-backup
    restart: unless-stopped
    command: ["python", "-m", "app.scripts.backup_daemon"] # 覆盖默认的 uvicorn 启动命令
    environment:
      TZ: ${TZ:-Asia/Shanghai}
      DATA_ROOT: /data
      APP_PORT: "8080"
      APP_PASSWORD: ""              # 备份进程不起 HTTP 服务，不需要口令
      BACKUP_CRON_ENABLED: ${BACKUP_CRON_ENABLED:-false}
      RETENTION_DAILY: ${RETENTION_DAILY:-7}
      RETENTION_WEEKLY: ${RETENTION_WEEKLY:-4}
      RETENTION_MONTHLY: ${RETENTION_MONTHLY:-12}
    volumes:
      - "${DATA_HOST_DIR:-./data}:/data" # 与 app 挂同一个目录，才能读到数据库
    depends_on:
      app:
        condition: service_healthy  # 必须等 app 探活通过才启动，避免读到半初始化的库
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

## 🆙 升级与回滚

升级前**先做一次快照**（「设置 → 备份 → 立即创建快照」）。如果新版本改了表结构，回滚旧镜像不会自动回滚数据。

```bash
cd baby-growth
git pull
docker compose up -d --build      # 重建镜像并重启，数据目录不动
docker compose ps                 # 等 app 变成 (healthy)
```

回滚：

```bash
git checkout <上一个可用的 tag 或 commit>
docker compose up -d --build
```

> 镜像名固定是 `baby-growth:local`，每次构建都会覆盖。想留旧版本，构建完手动存档：`docker tag baby-growth:local baby-growth:v1.0.2`。

## 🚑 排障

| 现象 | 原因 | 处理 |
|---|---|---|
| 容器一直 `Restarting`，日志报 `unable to open database file` / `Permission denied` | 数据目录属主不是 uid 1000 | `sudo chown -R 1000:1000 <DATA_HOST_DIR>`，再 `docker compose restart` |
| 容器 `Restarting`，日志报 `port is already allocated` | 8080 被别的程序占用 | 改 `.env` 里的 `APP_PORT`，重新 `up -d` |
| 宿主机能开、手机打不开 | `APP_BIND=127.0.0.1` | 改 `0.0.0.0`，并确认防火墙放行该端口 |
| 页面能开，但所有操作都提示 `40101` | 服务端设了 `APP_PASSWORD`，当前浏览器还没填 | 「设置 → 安全」填一次并保存 |
| `/healthz` 返回 503 | 数据库缺失，或 `integrity_check` 没过 | 看 `docker compose logs app`；必要时从 `backups/db/daily/` 取快照恢复 |
| 记录时间差 8 小时 | 容器时区没生效 | `.env` 设 `TZ=Asia/Shanghai`，重建容器 |
| 构建长时间卡在 `Building wheel for Pillow` | 当前架构没匹配到预编译 wheel（ARM 机型或网络受限） | 确认能访问 PyPI；ARM 机器确认拉的是 arm64 镜像而非模拟 amd64 |
| 写入报 `database is locked` | 有第二个进程在写同一个库（典型：库被放进了同步盘） | 确认没有别的容器 / 同步程序碰这个文件 |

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
