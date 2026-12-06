<div align="center">
  <img src="assets/logo/logo.svg" width="96" alt="孩子成长记录">
  <h1>孩子成长记录</h1>
  <p>自托管的家庭成长档案 · 数据只留在你自己的 NAS 上</p>
  <p>
    <img alt="license" src="https://img.shields.io/badge/license-MIT-e2543a">
    <img alt="docker" src="https://img.shields.io/badge/docker%20compose-ready-2496ED?logo=docker&logoColor=white">
    <img alt="python" src="https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white">
    <img alt="react" src="https://img.shields.io/badge/react-18-61DAFB?logo=react&logoColor=white">
    <img alt="sqlite" src="https://img.shields.io/badge/sqlite-WAL%20%2B%20FTS5-003B57?logo=sqlite&logoColor=white">
    <img alt="ai" src="https://img.shields.io/badge/built%20with-AI-8A63D2">
  </p>
</div>

<p align="center">
  <img src="assets/screenshots/growth.svg" width="32%" alt="成长曲线">
  <img src="assets/screenshots/milestones.svg" width="32%" alt="大事记时间线">
  <img src="assets/screenshots/photos.svg" width="32%" alt="相册">
</p>

把体重、身长、头围画成看得懂的曲线，把里程碑和照片连成时间线，辅食食谱随手查，还带一份能离线检索的育儿百科。

全部数据就是一个目录：一个 SQLite 文件加一堆图片。**备份 = 打包这个目录，迁移 = 把它拷走**，不依赖任何云服务。

---

## ✨ 能做什么

| | 功能 | 一句话 |
|---|---|---|
| 📈 | **成长曲线** | 按 WHO 标准画 P3 / P50 / P97 参考带，早产儿自动用矫正月龄 |
| 🕒 | **大事记** | 倒序时间线，可关联照片并设封面 |
| 🖼️ | **相册** | 自动去重、生成缩略图、**剥掉照片里的 GPS 定位**，删除进回收站 |
| 🍲 | **食谱** | 按月龄筛选，食材标过敏原，附辅食添加原则 |
| 📖 | **育儿百科** | 导入单文件 HTML，全文搜索 + 章节跳转，完全离线 |
| 👨‍👩‍👧 | **多孩** | 数据按孩子隔离，一个实例记多个娃 |
| 💾 | **一致性备份** | 走 SQLite 在线备份 API，附完整性检查与校验清单 |

## 🚀 三步跑起来

前置：NAS 上已装 Docker 与 Compose v2（群晖 Container Manager、绿联、威联通都自带）。

**1. 建数据目录**（SSH 登录 NAS 后执行）

```bash
sudo mkdir -p /volume1/docker/baby-growth/data
sudo chown -R 1000:1000 /volume1/docker/baby-growth/data
```

**2. 放一份 compose**（镜像已发布，**不用下载源码、不用构建**）

```yaml
services:
  app:
    image: ghcr.io/utopia123/baby-growth:latest
    restart: unless-stopped
    ports:
      - "8080:8080"
    volumes:
      - "${DATA_HOST_DIR:-./data}:/data"
```

同目录再写一个 `.env`，把数据目录指向 NAS 上的绝对路径：

```dotenv
DATA_HOST_DIR=/volume1/docker/baby-growth/data
```

**3. 起服务**

```bash
docker compose up -d
```

镜像约 300 MB，首次拉取 1–3 分钟。完成后用手机或电脑打开：

```
http://<NAS 的 IP>:8080
```

首次进入先在「儿童档案」录入孩子，再录第一条生长记录。

<details>
<summary><b>🔧 需要访问口令 / 定时备份？展开完整版 compose</b></summary>

<br>

```yaml
services:
  app:
    image: ghcr.io/utopia123/baby-growth:latest
    container_name: baby-growth-app
    restart: unless-stopped
    ports:
      - "8080:8080"
    environment:
      TZ: Asia/Shanghai
      APP_PASSWORD: 换成你自己的口令
      BACKUP_CRON_ENABLED: "true"
    volumes:
      - "${DATA_HOST_DIR:-./data}:/data"
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8080/healthz', timeout=3).read()"]
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 20s

  backup:
    image: ghcr.io/utopia123/baby-growth:latest
    container_name: baby-growth-backup
    restart: unless-stopped
    command: ["python", "-m", "app.scripts.backup_daemon"]
    environment:
      TZ: Asia/Shanghai
      BACKUP_CRON_ENABLED: "true"
    volumes:
      - "${DATA_HOST_DIR:-./data}:/data"
    depends_on:
      app:
        condition: service_healthy
```

`backup` 容器只在 `BACKUP_CRON_ENABLED=true` 时才有意义；默认 `false` 时它只是驻留，不备份任何东西——日常手动备份在界面里点「立即创建快照」就够。

想改代码自己构建：`git clone` 后把两处 `image:` 换成 `build: .`，再 `docker compose up -d --build`。

</details>

## ⚙️ 配置项

配置全部走 `.env`（容器内数据根固定为 `/data`）：

| 变量 | 默认值 | 说明 |
|---|---|---|
| `DATA_HOST_DIR` | `./data` | NAS 上的数据目录，**必须是绝对路径** |
| `APP_BIND` | `0.0.0.0` | 监听地址。默认局域网可访问；改 `localhost` 只有 NAS 自己能开 |
| `APP_PORT` | `8080` | 宿主机端口，被占用就换一个 |
| `APP_PASSWORD` | 空 | 单一口令。留空 = 关闭鉴权，同网段任何设备都能读写 |
| `TZ` | `Asia/Shanghai` | 时区，影响所有时间显示 |
| `BACKUP_CRON_ENABLED` | `false` | 是否开启定时快照 |
| `RETENTION_DAILY/WEEKLY/MONTHLY` | `7 / 4 / 12` | 日 / 周 / 月快照保留份数 |

设了口令之后，**每个浏览器都要在「设置 → 安全」里填一次**（存在 localStorage）。没填的话所有接口返回 `40101`，页面看起来像坏了。

## 🐳 各 NAS 平台

| 平台 | 代码怎么放 | 数据目录 | 主要坑 |
|---|---|---|---|
| **群晖 DSM 7** | Container Manager → 项目 → 新建；或 SSH 到 `/volume1/docker/` 再 `git clone` | `/volume1/docker/baby-growth/data` | 目录属主是 `root`，必须 `chown 1000:1000`；防火墙要放行端口 |
| **绿联 UGOS** | 文件管理上传，或 SSH | `/volume1/docker/baby-growth/data` | 同上；非 `/volume1` 分区的路径要自己确认 |
| **威联通 QTS** | Container Station，或 SSH 到 `/share/Container/` | `/share/Container/baby-growth/data` | 共享文件夹默认属主不是 1000 |
| **其他 Linux / 软路由** | `git clone` 到家目录 | `/srv/baby-growth/data` | 记得开 `ufw` / `firewalld` 端口 |

> 只用图形界面、不敲 `docker compose` 的 NAS：把两个服务分别建成两个容器，**镜像填同一个**（先构建一次），`backup` 容器启动命令改成 `python -m app.scripts.backup_daemon`，卷映射照 compose 抄。

## 💾 备份 · 恢复 · 迁移

**备份**：界面「设置 → 备份 → 立即创建快照」，生成 `backups/db/daily/YYYYMMDD.db` + 完整性检查结果 + sha256 清单。

⚠️ **不要直接 `cp` 正在使用的数据库**：WAL 模式下未合并的事务会丢，运气差还会拷到撕裂页。

**恢复**：

```bash
docker compose down
# 取回快照 → 校验 → 覆盖 data/db/growth.db → 删掉残留的 -wal / -shm
docker compose up -d
```

**迁移**：`data/` 目录 + `docker-compose.yml` + `.env` 拷到新机器，`up -d` 即可。

<details>
<summary><b>🆙 升级与回滚</b></summary>

<br>

升级前先做一次快照——新版本若改了表结构，回滚旧镜像不会自动回滚数据。

```bash
git pull
docker compose up -d --build
```

回滚：`git checkout <上一个可用的 tag>` 后重新 `up -d --build`。

</details>

<details>
<summary><b>🚑 排障：8 条常见故障</b></summary>

<br>

| 现象 | 原因 | 处理 |
|---|---|---|
| 容器反复重启，日志报 `Permission denied` | 数据目录属主不是 uid 1000 | `sudo chown -R 1000:1000 <DATA_HOST_DIR>` 后 `docker compose restart` |
| 容器 `Restarting`，报 `port is already allocated` | 8080 被别的程序占了 | 改 `.env` 的 `APP_PORT` |
| 在 NAS 上能开、手机打不开 | `APP_BIND` 被改成了 `localhost` | 改回 `0.0.0.0`，确认防火墙放行 |
| 页面能开，操作都提示 `40101` | 设了口令，浏览器还没填 | 「设置 → 安全」填一次 |
| `/healthz` 返回 503 | 数据库缺失或完整性检查没过 | 看 `docker compose logs app`，必要时从 `backups/` 恢复 |
| 时间差 8 小时 | 容器时区没生效 | `.env` 设 `TZ=Asia/Shanghai` |
| 构建卡在 `Building wheel for Pillow` | 架构没匹配到预编译 wheel | 确认能访问 PyPI；ARM 机器确认拉的是 arm64 |
| 写入报 `database is locked` | 库被放进了同步盘，有第二个进程在写 | 数据目录移出同步区 |

</details>

## 📖 育儿百科

仓库**不包含任何第三方百科正文**（版权原因）。请自行准备一份自包含 HTML，通过「设置 → 百科 → 导入」或命令行导入：

```bash
python -m app.scripts.import_encyclopedia /path/to/encyclopedia.html
```

导入会切分章节、重建全文索引并做冒烟检查（搜「辅食」应命中第 5 章），重复导入幂等、可回滚。

> 百科内容仅供家庭参考，不能替代医生面诊。

## 🧱 技术栈

后端 Python 3.11 + FastAPI 单进程（同时托管 API 与前端）· SQLite（WAL + FTS5）· React 18 + Vite + TypeScript + ECharts · Pillow 处理图片 · Docker Compose 两容器。

<details>
<summary><b>📁 目录结构与本地开发</b></summary>

<br>

```
app/           后端：api / services / repositories / db / core / scripts
web/           前端：React + Vite
seeds/         WHO 参考数据、百科提示文案
tests/         pytest 用例
assets/        图标与截图
data/          运行时目录模板（真实数据在 DATA_HOST_DIR）
```

本地跑起来：

```bash
pip install -r requirements.txt -r requirements-dev.txt
cd web && npm install && npm run build && cd ..
DATA_ROOT=./data uvicorn app.main:app --host localhost --port 8080
python -m pytest tests/ -q
```

常用脚本：`import_who_csv`（重导 WHO 数据）、`import_encyclopedia`（导入百科）、`snapshot_cli`（手动快照）、`snapshot_cli --status`（备份状态）。

</details>

## ⚠️ 已知限制

- 定时快照、失败告警、数据导出向导目前只有骨架，未实现完整业务逻辑。
- WHO 参考数据是权威近似值（150 行），可替换 `seeds/who/who_reference.csv` 后重新导入。
- 两字关键词（如「辅食」）走 LIKE 兜底——FTS5 trigram 只索引 3 字符以上片段；检索仍完全离线。
- 镜像由 GitHub Actions 自动构建（amd64 + arm64），`main` 为 `latest`，tag 为版本号。

## 🤖 关于本项目

代码、测试与文档由 **AI 辅助构建**，经人工审阅后发布。使用前请自行评估适用性。

涉及儿童健康的功能（生长曲线解读、育儿百科内容）**仅作参考，不能替代专业医疗建议**。

## 📄 许可证

[MIT](LICENSE)
