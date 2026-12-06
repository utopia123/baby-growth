"""R-04 可选口令鉴权、R-01/R-02 基础设施静态核对、静态前端托管。"""

from __future__ import annotations

from app.config import BASE_DIR

from tests.conftest import create_child


def test_password_disabled_allows_anonymous(client):
    """可选口令关闭（默认）时 API 无需 header 即可访问。"""
    response = client.get("/api/children")
    assert response.status_code == 200
    assert response.json()["code"] == 0
    assert client.post(
        "/api/children",
        json={"name": "匿名创建", "birth_date": "2025-01-01", "sex": "M"},
    ).status_code == 201


def test_password_enabled_returns_40101(client, monkeypatch):
    """开启口令后：缺失/错误口令 40101，正确口令放行；healthz 不受影响。"""
    monkeypatch.setattr("app.api.deps.APP_PASSWORD", "s3cret-pw")

    missing = client.get("/api/children")
    assert missing.status_code == 401
    assert missing.json()["code"] == 40101
    assert missing.json()["data"] is None

    wrong = client.get("/api/children", headers={"X-App-Password": "wrong"})
    assert wrong.status_code == 401
    assert wrong.json()["code"] == 40101

    correct = client.get("/api/children", headers={"X-App-Password": "s3cret-pw"})
    assert correct.status_code == 200

    # 写接口同样受保护
    denied_post = client.post(
        "/api/growth/records",
        json={"child_id": 1, "measured_at": "2025-01-01", "weight_kg": 3.0},
    )
    assert denied_post.status_code == 401
    assert denied_post.json()["code"] == 40101

    # 健康检查无需口令
    assert client.get("/healthz").status_code == 200


def test_password_enabled_allows_all_business_routers(client, monkeypatch):
    """每个业务 router 都挂了口令依赖，不能出现漏挂的端点。"""
    child = create_child(client)  # 先在关闭口令时建好数据
    assert child["id"] >= 1
    monkeypatch.setattr("app.api.deps.APP_PASSWORD", "s3cret-pw")

    endpoints = [
        client.get("/api/children"),
        client.get("/api/growth/records?child_id=1"),
        client.get("/api/growth/curve?child_id=1"),
        client.get("/api/milestones?child_id=1"),
        client.get("/api/photos"),
        client.get("/api/recipes"),
        client.get("/api/encyclopedia/version"),
        client.get("/api/encyclopedia/search?q=辅食"),
        client.get("/api/backup/status"),
    ]
    assert all(r.status_code == 401 for r in endpoints), [
        (r.request.url.path, r.status_code) for r in endpoints
    ]


def test_static_frontend_served(client):
    """构建产物由后端托管：访问 / 返回 HTML。"""
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")


def test_docs_endpoints_disabled(client):
    """接口清单不对外暴露：/docs、/redoc、/openapi.json 都应 404。"""
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404, path


def test_spa_route_falls_back_to_index(client):
    """浏览器直接访问 /settings 这类前端路由时，应返回 HTML 而不是 JSON 404。"""
    page = client.get("/settings", headers={"Accept": "text/html"})
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert "<div id=\"root\">" in page.text

    # 接口路径仍然返回 JSON 404
    api = client.get("/api/does-not-exist", headers={"Accept": "text/html"})
    assert api.status_code == 404
    assert api.json()["code"] == 40401


def test_docker_compose_static_checks():
    """静态核对 docker-compose：单文件两容器、监听地址可配置、卷映射可配置。"""
    text = (BASE_DIR / "docker-compose.yml").read_text(encoding="utf-8")
    assert "${DATA_HOST_DIR:-./data}:/data" in text
    assert "${APP_BIND:-0.0.0.0}:${APP_PORT:-8080}:8080" in text
    assert "services:" in text
    assert "app:" in text and "backup:" in text
    assert "ports:" in text
    assert "APP_PASSWORD: ${APP_PASSWORD:-}" in text
    assert "service_healthy" in text


def test_dockerfile_static_checks():
    """静态核对 Dockerfile：多阶段构建 + uid=1000 非 root + 单进程托管。"""
    text = (BASE_DIR / "Dockerfile").read_text(encoding="utf-8")
    assert "AS web-build" in text
    assert "FROM python:3.11-slim" in text
    assert "USER 1000:1000" in text
    assert 'CMD ["uvicorn", "app.main:app"' in text
    assert "npm run build" in text


def test_env_example_has_password_switch():
    """可选口令开关有环境变量样例（空 = 关闭）。"""
    text = (BASE_DIR / ".env.example").read_text(encoding="utf-8")
    assert "APP_PASSWORD" in text
    assert "DATA_ROOT" in text or "TZ" in text
