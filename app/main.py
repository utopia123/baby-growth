"""FastAPI 应用入口：注册路由、挂载静态资源、异常包装、启动初始化（R-03/R-22）。

单进程同时托管 API（/api/*）、静态前端（/）、照片（/media）与百科（/encyclopedia）。
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from app.config import APP_PASSWORD

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from app.api import backup, children, encyclopedia, growth, health, media, milestones, photos, recipes
from app.api.errors import install_error_handlers
from app.config import ENCYCLOPEDIA_DIR, PHOTOS_DIR, STATIC_DIR, ensure_dirs
from app.db.connection import close_thread_connection
from app.db.init_db import init_db
from app.services.scheduler import start_background


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """启动即幂等建库、导入 WHO 参考数据并确保目录结构就位。"""
    ensure_dirs()
    init_db()
    start_background()
    yield
    # 关停时释放本线程的复用连接，避免库文件被占着（Windows 上会挡住恢复/覆盖）
    close_thread_connection()


# 不暴露 /docs 与 /openapi.json：接口清单只对局域网内会用的人有意义，
# 开着等于把全部字段结构交给任何能扫到端口的人。
app = FastAPI(
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    title="孩子成长记录应用",
    description="家庭本地成长档案：成长曲线、大事记、相册、食谱、育儿百科与一致性备份",
    version="1.0.0",
    lifespan=lifespan,
)

install_error_handlers(app)

COOKIE_NAME = "app_pw"
COOKIE_MAX_AGE = 60 * 60 * 24 * 365


@app.middleware("http")
async def remember_password(request: Request, call_next):
    """带对了 X-App-Password 就顺手种一个 HttpOnly cookie。

    ``<img src>`` 没法自定义请求头，前端老版本也不会写 cookie；由服务端在
    任何一次成功的带口令请求后下发，图片就能自动带上，不依赖前端版本。
    """
    response = await call_next(request)
    if not APP_PASSWORD:
        return response
    provided = request.headers.get("x-app-password")
    if provided == APP_PASSWORD and request.cookies.get(COOKIE_NAME) != APP_PASSWORD:
        response.set_cookie(
            COOKIE_NAME,
            APP_PASSWORD,
            max_age=COOKIE_MAX_AGE,
            httponly=True,
            samesite="lax",
            path="/",
        )
    return response

# API 路由先注册；静态挂载放最后，避免 "/" 通配吞掉 API 请求
app.include_router(health.router)
app.include_router(children.router)
app.include_router(growth.router)
app.include_router(milestones.router)
app.include_router(photos.router)
app.include_router(recipes.router)
app.include_router(encyclopedia.router)
app.include_router(backup.router)
app.include_router(media.router)

# 启动前确保目录存在（源码首次运行 / 测试环境同样安全）
# 注意：/media 与 /encyclopedia 走 app/api/media.py 的鉴权路由，
# 不再用 StaticFiles 直接挂载，否则拿到 URL 就能绕过口令看图。
ensure_dirs()
app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
