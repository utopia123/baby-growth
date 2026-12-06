"""R-19~R-22 百科：HTML 内嵌、FTS5 搜索、导入幂等、冒烟与版本回滚。"""

from __future__ import annotations

from datetime import datetime

from app.config import CURRENT_HTML
from app.db.connection import db_connection


class _FakeDateTime:
    """保证连续导入产生不同版本号，避免同秒 version 唯一键冲突。"""

    _counter = 0

    @classmethod
    def now(cls):
        cls._counter += 1
        return datetime(2026, 1, 1, 0, 0, cls._counter)


def _build_html(title: str = "育儿百科 v1", include_food: bool = True) -> str:
    """构造自包含单文件 HTML：16 章 + 术语/决策/速查附录，ch05 含辅食正文。"""
    parts = [
        "<!DOCTYPE html><html><head><meta charset='utf-8'>",
        f"<title>{title}</title></head><body><h1>{title}</h1>",
    ]
    for index in range(1, 17):
        chapter = f"ch{index:02d}"
        body = f"<p>这是第 {index} 章的正文，用于验证章节切块与离线全文检索。</p>"
        if chapter == "ch05":
            body += (
                "<p>辅食添加一般从满 6 月龄开始，富铁起步，单一引入并观察 3~5 天。"
                "辅食添加需要循序渐进，每次只引入一种新食材。</p>"
                if include_food
                else "<p>本章介绍日常作息安排与家庭安全注意事项，不涉及喂养主题。</p>"
            )
        parts.append(f"<h2 id='{chapter}'>第{index}章 测试章节</h2>{body}")
    parts.append("<h2 id='glossary'>术语表</h2><p>术语表正文内容。</p>")
    parts.append("<h2 id='decisions'>决策表</h2><p>决策表正文内容。</p>")
    parts.append("<h2 id='quickref'>速查表</h2><p>速查表正文内容。</p>")
    parts.append("<p id='ch_growth'>生长曲线解读参考说明。</p>")
    parts.append("</body></html>")
    return "".join(parts)


def _import(client, html: str, filename: str = "book.html", source_url: str | None = None):
    return client.post(
        "/api/encyclopedia/import",
        files={"file": (filename, html.encode("utf-8"), "text/html")},
        data={} if source_url is None else {"source_url": source_url},
    )


def test_import_idempotency_search_and_content(client):
    """R-19/R-20/R-21：导入→冒烟→幂等→「辅食」命中 ch05→深链锚点→正文可读。"""
    html = _build_html()

    first = _import(client, html, source_url="https://example.test/book")
    assert first.status_code == 200, first.text
    result = first.json()["data"]
    assert result["smoke_test"] == "ok"
    assert result["reused"] is False
    assert result["chapter_count"] == 19

    version = client.get("/api/encyclopedia/version").json()["data"]
    assert version["version"] == result["version"]
    assert version["source_url"] == "https://example.test/book"
    assert version["is_current"] is True
    assert version["chapter_count"] == 19
    assert CURRENT_HTML.exists()
    assert "育儿百科 v1" in CURRENT_HTML.read_text(encoding="utf-8")

    # 二字短查询走 LIKE 兜底，仍须命中 ch05 并高亮
    short = client.get("/api/encyclopedia/search?q=辅食").json()["data"]
    assert short["total"] >= 1
    assert any(hit["chapter"] == "ch05" for hit in short["hits"])
    assert any("<mark>辅食</mark>" in hit["snippet"] for hit in short["hits"])
    assert any(hit["anchor"] == "ch05" for hit in short["hits"])

    # 四字查询走原生 trigram MATCH 路径
    long = client.get("/api/encyclopedia/search?q=辅食添加").json()["data"]
    assert long["total"] >= 1
    assert any(hit["chapter"] == "ch05" for hit in long["hits"])

    content = client.get("/api/encyclopedia/content")
    assert content.status_code == 200
    assert "育儿百科 v1" in content.text

    # 重复导入同一内容：幂等，不新增版本
    second = _import(client, html)
    assert second.status_code == 200
    assert second.json()["data"]["reused"] is True
    assert second.json()["data"]["version"] == version["version"]
    with db_connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM encyclopedia_versions").fetchone()[0] == 1


def test_import_new_version_and_rollback(client, monkeypatch):
    """R-21：导入新版切指针，再回滚到旧版并同步 current.html/version.json。"""

    _FakeDateTime._counter = 0
    monkeypatch.setattr("app.scripts.import_encyclopedia.datetime", _FakeDateTime)

    v1 = _import(client, _build_html("育儿百科 v1")).json()["data"]
    v2 = _import(client, _build_html("育儿百科 v2")).json()["data"]
    assert v2["version"] != v1["version"]
    assert client.get("/api/encyclopedia/version").json()["data"]["version"] == v2["version"]
    assert "育儿百科 v2" in CURRENT_HTML.read_text(encoding="utf-8")
    with db_connection() as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM encyclopedia_versions WHERE is_current = 1"
        ).fetchone()[0] == 1

    rolled = client.post("/api/encyclopedia/rollback")
    assert rolled.status_code == 200
    assert rolled.json()["data"]["version"] == v1["version"]
    assert client.get("/api/encyclopedia/version").json()["data"]["version"] == v1["version"]
    assert "育儿百科 v1" in CURRENT_HTML.read_text(encoding="utf-8")
    # 回滚后索引仍可用
    assert any(
        hit["chapter"] == "ch05"
        for hit in client.get("/api/encyclopedia/search?q=辅食").json()["data"]["hits"]
    )


def test_rollback_without_previous_version_returns_40401(client):
    """异常路径：没有任何上一版本时回滚返回 40401。"""
    response = client.post("/api/encyclopedia/rollback")
    assert response.status_code == 404
    assert response.json()["code"] == 40401


def test_failed_smoke_test_rolls_back_to_previous(client, monkeypatch):
    """异常路径：切不出章节时导入失败，回滚到上一版本并保留旧索引。"""
    _FakeDateTime._counter = 0
    monkeypatch.setattr("app.scripts.import_encyclopedia.datetime", _FakeDateTime)
    good = _import(client, _build_html("育儿百科 正常版")).json()["data"]
    assert good["smoke_test"] == "ok"

    broken = "<html><body><p>这份文件没有任何 h2 分章，无法切块。</p></body></html>"
    bad = client.post(
        "/api/encyclopedia/import",
        files={"file": ("broken.html", broken.encode("utf-8"), "text/html")},
    )
    assert bad.status_code == 500, bad.text
    assert bad.json()["code"] == 50001
    assert "切出任何章节" in bad.json()["message"]

    current = client.get("/api/encyclopedia/version").json()["data"]["version"]
    assert current == good["version"]
    assert "育儿百科 正常版" in CURRENT_HTML.read_text(encoding="utf-8")
    hits = client.get("/api/encyclopedia/search?q=辅食").json()["data"]["hits"]
    assert any(hit["chapter"] == "ch05" for hit in hits)


def test_import_accepts_book_without_food_chapter(client):
    """换一本书（章节 id 不同、没有「辅食」）也该能导入成功。"""
    html = (
        "<html><body><h1>另一本育儿书</h1>"
        + "".join(
            f"<h2 id='sec{i:02d}'>第{i}节 睡眠</h2><p>第 {i} 节讲的是婴儿睡眠节律与夜醒处理。</p>"
            for i in range(1, 6)
        )
        + "</body></html>"
    )
    response = client.post(
        "/api/encyclopedia/import",
        files={"file": ("other.html", html.encode("utf-8"), "text/html")},
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"]["smoke_test"] == "ok"


def test_missing_html_returns_40401(client):
    """异常路径：导入不存在的 HTML 文件返回 40401。"""
    response = client.post("/api/encyclopedia/import", json={"html_path": "不存在.html"})
    assert response.status_code == 404
    assert response.json()["code"] == 40401


def test_import_book_with_chapters_but_no_food(client):
    """复现用户遇到的场景：章节齐全、但正文里没有「辅食」。

    旧实现的冒烟验证写死「辅食必须命中 ch05」，这类书会被直接判失败回滚。
    """
    html = _build_html("没有辅食章节的百科", include_food=False)
    response = client.post(
        "/api/encyclopedia/import",
        files={"file": ("nofood.html", html.encode("utf-8"), "text/html")},
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["smoke_test"] == "ok"
    assert data["chapter_count"] >= 16  # 16 章 + 术语/决策/速查附录


def test_chapters_endpoint_returns_anchor_and_title(client):
    """章节导航要用百科自己的标题，而不是前端写死的一份。"""
    html = (
        "<html><body>"
        + "".join(
            f"<h2 id='ch{index:02d}'>第{index}章 测试标题{index}</h2><p>第 {index} 章正文。</p>"
            for index in range(1, 4)
        )
        + "<h2 id='glossary'>术语表</h2><p>术语正文。</p>"
        + "</body></html>"
    )
    assert client.post(
        "/api/encyclopedia/import",
        files={"file": ("nav.html", html.encode("utf-8"), "text/html")},
    ).status_code == 200

    chapters = client.get("/api/encyclopedia/chapters").json()["data"]
    anchors = [item["anchor"] for item in chapters]
    assert anchors[:3] == ["ch01", "ch02", "ch03"]
    assert chapters[0]["title"] == "第1章 测试标题1"
    assert any(item["anchor"] == "glossary" for item in chapters)


def test_chapters_endpoint_empty_without_import(client):
    assert client.get("/api/encyclopedia/chapters").json()["data"] == []


def test_chapters_use_section_ids_not_toc_headings(client):
    """很多书用 <section id="ch01"><h3>标题</h3> 包章节，目录用 h1/h2。

    章节导航必须认 section 上的 chNN，不能把目录条目当成章节。
    """
    topics = ["新生儿护理", "生长发育与曲线", "母乳喂养", "配方粉与混合喂养", "辅食添加"]
    body = "".join(
        f"<section id='ch{index:02d}'><h3>{title}</h3><p>{title}的正文内容。</p></section>"
        for index, title in enumerate(topics, start=1)
    )
    toc = (
        "<h1>育儿百科知识库</h1>"
        "<h2 id='framework'>核心框架 13 条决策心法</h2>"
        "<h2 id='quickref'>速查决策表</h2>"
        "<h2 id='methods'>方法与技术 14 项操作</h2>"
    )
    html = f"<html><body>{toc}{body}<section id='glossary'><h3>术语表</h3><p>术语。</p></section></body></html>"
    assert client.post(
        "/api/encyclopedia/import",
        files={"file": ("book2.html", html.encode("utf-8"), "text/html")},
    ).status_code == 200

    chapters = client.get("/api/encyclopedia/chapters").json()["data"]
    anchors = [item["anchor"] for item in chapters]
    assert anchors[:5] == ["ch01", "ch02", "ch03", "ch04", "ch05"]
    assert chapters[0]["title"] == "新生儿护理"
    assert "framework" not in anchors
    assert "glossary" in anchors


def test_served_html_expands_chapters_and_keeps_book_search(client):
    """响应百科正文时展开折叠章节；书内搜索脚本要保留（搜索是刚需）。"""
    html = (
        "<html><body><h1>测试书</h1>"
        "<details class='chapter' id='ch1' open><summary><span class='tt'>第1章 甲</span></summary><p>甲正文。</p></details>"
        "<details class='chapter' id='ch2'><summary><span class='tt'>第2章 乙</span></summary><p>乙正文。</p></details>"
        "<script>alert('xss')</script>"
        "<h2 id='ch3'>第3章 丙</h2><p>丙正文。</p>"
        "</body></html>"
    )
    assert client.post(
        "/api/encyclopedia/import",
        files={"file": ("fold.html", html.encode("utf-8"), "text/html")},
    ).status_code == 200

    body = client.get("/encyclopedia/current.html").text
    assert body.count("<details") == 2
    assert body.count(" open>") >= 2  # ch1 本来就 open，ch2 被补上
    # 脚本保留：iframe 用 allow-scripts（不带 allow-same-origin）隔离执行
    assert "<script" in body
