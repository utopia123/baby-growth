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

跑在你自己 NAS 上，数据不经过任何第三方服务器。

---

## ✨ 能做什么

| | 功能 | 一句话 |
|---|---|---|
| 📈 | **成长曲线** | 按 WHO 标准画 P3 / P50 / P97 参考带，早产儿自动用矫正月龄 |
| 🕒 | **大事记** | 倒序时间线，可关联照片并设封面 |
| 🖼️ | **相册** | 自动去重、生成缩略图、剥掉照片里的定位信息，删除进回收站 |
| 🍲 | **食谱** | 按月龄筛选，食材标过敏原，附辅食添加原则 |
| 📖 | **育儿百科** | 导入一份离线 HTML，支持全文搜索与章节跳转 |
| 👨‍👩‍👧 | **多孩** | 数据按孩子隔离，一个实例记多个娃 |
| 💾 | **快照备份** | 网页上点一下生成一致性快照，附完整性检查与校验清单 |

## 🚀 部署

需要 NAS 上已经装好 Docker（群晖的 Container Manager、绿联、威联通都自带）。

**1. 新建一个文件夹**，在里面放一个 `docker-compose.yml`（每行注释都写了干什么，改不改都行）：

```yaml
services:
  app:
    image: ghcr.io/utopia123/baby-growth:latest
    container_name: baby-growth
    user: "0:0"                    # 免 chown 的便利做法；想更严格就删掉本行并对 data 目录 chown 1000:1000
    restart: unless-stopped        # 开机自启；手动 stop 后不再拉起
    environment:
      TZ: Asia/Shanghai            # 时区，影响所有时间显示
      APP_PASSWORD: ""             # 留空 = 不设密码；设了之后每台设备要在「设置 → 安全」里填一次
    ports:
      - "8080:8080"                # 冒号左边是 NAS 端口，被占用就换，例如 18080:8080
    volumes:
      - ./data:/data               # 数据目录，想放别的盘就改成绝对路径
```

**2. 启动**

```bash
docker compose up -d
```

首次会拉一个约 300 MB 的镜像，1–3 分钟。

**3. 打开浏览器**

```
http://<NAS 的 IP>:8080
```

进去先在「档案」里建一个孩子，再录第一条记录。

数据就落在 compose 同级的 `data/` 目录里。备份频率、保留份数、百科导入这些都在网页的「设置」里改，不用动 compose。

<details>
<summary><b>🚑 常见问题</b></summary>

<br>

| 现象 | 原因 | 处理 |
|---|---|---|
| 手机打不开，NAS 上能开 | 端口被防火墙挡了 | 在 NAS 防火墙放行对应端口 |
| 页面能开，操作都提示 `40101` | 设了口令，当前浏览器还没填 | 「设置 → 安全」填一次 |
| 时间差 8 小时 | 时区没生效 | compose 里确认 `TZ: Asia/Shanghai` |
| 换端口后打不开 | 只改了映射没改访问地址 | 用 `http://<NAS 的 IP>:新端口` 访问 |
| 想升级到新版本 | — | `docker compose pull && docker compose up -d` |

</details>

<details>
<summary><b>🛠 从源码构建</b></summary>

<br>

```bash
git clone https://github.com/utopia123/baby-growth.git
cd baby-growth
docker compose up -d --build
```

开发者参考：`pip install -r requirements.txt -r requirements-dev.txt`；`cd web && npm install && npm run build`；`python -m pytest tests/ -q`。

</details>

## 🔒 安全须知

- **口令默认关闭**，为了方便内网开箱即用。一旦要存照片，就把 `APP_PASSWORD` 设上。
- 设了口令之后，**照片和百科正文一样受保护**：`/media/...` 不再是公开静态目录，而是走鉴权路由。网页里的 `<img>` 靠口令写入的同名 cookie 通过校验。
- **不要把这个端口映射到公网**。要走公网，前面加一层反向代理上 HTTPS，并把来源限制在你能认的地址。
- 育儿百科的 HTML 按**不可信内容**处理：页面里用 `sandbox` 加载，脚本不会执行；即便导入的文件带恶意脚本，也读不到主应用的凭据。
- `user: "0:0"` 是为了免去 chown 的便利做法。想按非 root 跑，删掉这行并把 `data` 目录 `chown 1000:1000`，镜像本身就是以 uid 1000 运行的。

## 💾 数据与备份

- **数据**：`data/` 一个目录搞定（SQLite 数据库 + 照片 + 百科），整个拷走就等于完整迁移。
- **备份**：网页「设置 → 备份 → 立即创建快照」，一次会备两样东西：
  - `backups/db/daily/YYYYMMDD.db` —— 数据库一致性快照，附完整性检查与 sha256 清单
  - `backups/assets/YYYYMMDD/` —— **照片原图与百科正文**，同盘硬链接，几乎不占额外空间

  数据库能重建，照片不能，所以照片单独备一份。

- **自动备份**：compose 里加一行 `BACKUP_CRON_ENABLED: "true"`，每天 03:00 自动快照 + 清理回收站里超期的照片，不需要再挂第二个容器。

**恢复**：设置页里每条快照后面有「恢复」按钮，点一下确认即可；恢复后容器会自动重启，页面自己刷新。

不想点网页、或者容器起不来时，用命令行（先停容器）：

```bash
docker compose down
docker compose run --rm app python -m app.scripts.restore --list
docker compose run --rm app python -m app.scripts.restore --db backups/db/daily/20261206.db
docker compose up -d
```

恢复脚本会先核对 sha256、再对现行库做 `wal_checkpoint(TRUNCATE)`、覆盖后重跑完整性检查，任何一步不过都会回滚并保留 `growth.db.before-restore`。

想先演练不动线上数据，加 `--target /tmp/try.db` 恢复到另一个文件验证即可。

⚠️ 别直接 `cp` 正在使用的数据库文件，容易拷到一半撕裂。

## 📖 育儿百科

仓库不含任何第三方百科正文（版权原因）。自己准备一份自包含的 HTML，在网页「设置 → 百科」里导入即可，导入后支持全文搜索和章节跳转，完全离线。

> 百科内容仅供家庭参考，不能替代医生面诊。

## 🧱 技术栈

Python 3.11 + FastAPI 单进程（同时托管接口与页面）· SQLite（WAL + FTS5）· React 18 + Vite + TypeScript + ECharts · Pillow 处理图片 · Docker Compose 部署。

## ⚠️ 已知限制

- 定时快照、失败告警、数据导出向导目前只有骨架，未实现完整业务逻辑。
- WHO 参考数据是权威近似值（150 行），可替换 `seeds/who/who_reference.csv` 后重新导入。
- 两字关键词（如「辅食」）走 LIKE 兜底——FTS5 trigram 只索引 3 字符以上片段；检索仍完全离线。

## 🤖 关于本项目

代码、测试与文档由 **AI 辅助构建**，经人工审阅后发布。使用前请自行评估适用性。

涉及儿童健康的功能（生长曲线解读、育儿百科内容）**仅作参考，不能替代专业医疗建议**。

## 📄 许可证

[MIT](LICENSE)
