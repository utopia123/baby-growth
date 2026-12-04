"""FastAPI 应用入口：注册路由、挂载静态资源、异常包装、启动初始化（R-03/R-22）。

单进程同时托管 API（/api/*）、静态前端（/）、照片（/media）与百科（/encyclopedia）。
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api import backup, children, encyclopedia, growth, health, milestones, photos, recipes
from app.api.errors import install_error_handlers
from app.config import ENCYCLOPEDIA_DIR, PHOTOS_DIR, STATIC_DIR, ensure_dirs
from app.db.init_db import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """启动即幂等建库、导入 WHO 参考数据并确保目录结构就位。"""
    ensure_dirs()
    init_db()
    yield


app = FastAPI(
    title="孩子成长记录应用",
    description="家庭本地成长档案：成长曲线、大事记、相册、食谱、育儿百科与一致性备份",
    version="1.0.0",
    lifespan=lifespan,
)

install_error_handlers(app)

# API 路由先注册；静态挂载放最后，避免 "/" 通配吞掉 API 请求
app.include_router(health.router)
app.include_router(children.router)
app.include_router(growth.router)
app.include_router(milestones.router)
app.include_router(photos.router)
app.include_router(recipes.router)
app.include_router(encyclopedia.router)
app.include_router(backup.router)

# 启动前确保挂载目录存在（源码首次运行 / 测试环境同样安全）
ensure_dirs()
app.mount("/media", StaticFiles(directory=str(PHOTOS_DIR)), name="media")
app.mount(
    "/encyclopedia",
    StaticFiles(directory=str(ENCYCLOPEDIA_DIR)),
    name="encyclopedia",
)
app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
