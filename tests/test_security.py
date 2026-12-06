"""安全边界：媒体鉴权、路径穿越、百科导入路径、早产档案校验。"""

from __future__ import annotations

from app.config import PHOTOS_DIR

from tests.conftest import create_child, make_image_bytes, upload_photo


def test_media_requires_password_when_enabled(client, monkeypatch):
    """设了口令后，照片不能靠 URL 直接拿走。"""
    child = create_child(client)
    photo = upload_photo(client, make_image_bytes(), child["id"])["photo"]
    url = photo["thumb_url"]

    assert client.get(url).status_code == 200  # 未设口令时开放

    monkeypatch.setattr("app.api.media.APP_PASSWORD", "s3cret")

    assert client.get(url).status_code == 401

    # 三种带法都要能用：请求头、cookie（<img> 用）、查询参数
    assert client.get(url, headers={"X-App-Password": "s3cret"}).status_code == 200
    client.cookies.set("app_pw", "s3cret")
    assert client.get(url).status_code == 200
    client.cookies.clear()
    assert client.get(f"{url}?pw=s3cret").status_code == 200


def test_media_rejects_path_traversal(client):
    """``..`` 跳出照片目录一律 404，不泄露容器内其它文件。"""
    for attack in (
        "/media/../db/growth.db",
        "/media/..%2F..%2Fetc%2Fpasswd",
        "/media/%2e%2e/%2e%2e/app/main.py",
    ):
        response = client.get(attack)
        assert response.status_code == 404, attack


def test_media_missing_file_is_404(client):
    assert client.get("/media/thumbs/1970/01/nope.webp").status_code == 404


def test_encyclopedia_import_rejects_absolute_path(client):
    """网页导入只能读 incoming/，给绝对路径必须被拒。"""
    response = client.post(
        "/api/encyclopedia/import",
        json={"html_path": "/etc/hostname"},
    )
    assert response.status_code == 400
    assert response.json()["code"] == 40001

    traversal = client.post(
        "/api/encyclopedia/import",
        json={"html_path": "../../etc/passwd"},
    )
    assert traversal.status_code == 400


def test_encyclopedia_upload_still_works(client):
    """上传文件走的是接口自己写进 incoming 的路径，不能被上面的限制误伤。"""
    chapters = "".join(
        f"<h2 id='ch{index:02d}'>第{index}章 测试章节</h2>"
        + (
            "<p>辅食添加从满 6 月龄开始，富铁起步，单一引入并观察 3~5 天。</p>"
            if index == 5
            else f"<p>第 {index} 章正文，用于验证导入链路。</p>"
        )
        for index in range(1, 17)
    )
    html = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'></head><body>"
        f"<h1>安全用例百科</h1>{chapters}</body></html>"
    )
    response = client.post(
        "/api/encyclopedia/import",
        files={"file": ("book.html", html.encode("utf-8"), "text/html")},
    )
    assert response.status_code == 200, response.text


def test_preterm_child_requires_weeks_or_due_date(client):
    """早产儿没孕周也没预产期时，矫正月龄会被静默按足月算，必须拦住。"""
    response = client.post(
        "/api/children",
        json={
            "name": "早产宝",
            "birth_date": "2025-06-01",
            "sex": "F",
            "is_preterm": True,
        },
    )
    assert response.status_code == 400
    assert response.json()["code"] == 40001
    assert "早产" in response.json()["message"]

    # 填了孕周就放行
    ok = client.post(
        "/api/children",
        json={
            "name": "早产宝",
            "birth_date": "2025-06-01",
            "sex": "F",
            "is_preterm": True,
            "gestational_weeks": 32,
        },
    )
    assert ok.status_code == 201


def test_media_file_lives_under_photos_dir(client):
    """缩略图 URL 仍然指向 photos 目录，路径协议没变。"""
    child = create_child(client)
    photo = upload_photo(client, make_image_bytes(), child["id"])["photo"]
    relative = photo["thumb_url"].replace("/media/", "", 1)
    assert (PHOTOS_DIR / relative).is_file()


def test_api_call_plants_media_cookie(client, monkeypatch):
    """带对了口令的接口请求，应让服务端种下 HttpOnly cookie，图片自动可用。

    这是给「前端是旧版本、没写 cookie」的兜底：只要能调接口，图就能显示。
    """
    child = create_child(client)
    photo = upload_photo(client, make_image_bytes(), child["id"])["photo"]
    url = photo["thumb_url"]

    monkeypatch.setattr("app.api.media.APP_PASSWORD", "s3cret")
    monkeypatch.setattr("app.main.APP_PASSWORD", "s3cret")

    response = client.get("/api/children", headers={"X-App-Password": "s3cret"})
    assert response.status_code == 200
    cookie_header = response.headers.get("set-cookie", "")
    assert "app_pw=" in cookie_header
    assert "HttpOnly" in cookie_header

    # 浏览器后续的 <img> 请求会带上这个 cookie
    assert client.get(url).status_code == 200


def test_media_accepts_url_encoded_cookie(client, monkeypatch):
    """前端写 cookie 时会 encodeURIComponent，中文/空格口令要能对上。"""
    child = create_child(client)
    photo = upload_photo(client, make_image_bytes(), child["id"])["photo"]
    password = "口令 含空格"
    monkeypatch.setattr("app.api.media.APP_PASSWORD", password)

    from urllib.parse import quote

    client.cookies.set("app_pw", quote(password))
    assert client.get(photo["thumb_url"]).status_code == 200
