"""百科 HTML → FTS5 切块索引 + version.json + current.html 指针切换（R-19~R-21，§7.11）。

输入：人工从资料库导出的单文件自包含 HTML（默认位于 data/encyclopedia/incoming/）。
运行时零在线 API；重复内容按 sha256 幂等。
"""

from __future__ import annotations

import html as html_module
import json
import re
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from app.api.errors import ApiError
from app.config import (
    CURRENT_HTML,
    INCOMING_DIR,
    VERSIONS_DIR,
    VERSION_JSON,
)
from app.core.constants import CODE_INTERNAL, CODE_NOT_FOUND, CODE_VALIDATION
from app.core.dates import now_datetime_str
from app.core.hashing import sha256_file
from app.db.connection import write_transaction
from app.repositories.encyclopedia_repo import EncyclopediaRepo

# 来源标注：仅用于本地记录内容出处，非必需。可在导入时用 --source-url 覆盖。
DEFAULT_SOURCE_URL = "（本地导入，未提供来源 URL）"

# 业务深链固定 ch05 / ch_growth / ch_milestone；实际 HTML 锚点不同在此映射
ANCHOR_MAP = {
    "ch05": "ch05",
    "ch_growth": "ch_growth",
    "ch_milestone": "ch_milestone",
    "growth": "ch_growth",
    "milestone": "ch_milestone",
}

_CHAPTER_RE = re.compile(
    r"<h[12][^>]*\bid=['\"](ch\d{2}|glossary|decisions|quickref)['\"][^>]*>(.*?)</h[12]>",
    re.IGNORECASE | re.DOTALL,
)
# 通用章节：任何带 id 的 h1/h2。给「不是按 chNN 命名」的普通书用。
_GENERIC_CHAPTER_RE = re.compile(
    r"<h[12][^>]*\bid=['\"]([^'\"]+)['\"][^>]*>(.*?)</h[12]>",
    re.IGNORECASE | re.DOTALL,
)
# 最后一层兜底：连 id 都没有的 h2，按出现顺序编号
_PLAIN_HEADING_RE = re.compile(r"<h2[^>]*>(.*?)</h2>", re.IGNORECASE | re.DOTALL)
_ANCHOR_RE = re.compile(r"\bid=['\"]([^'\"]+)['\"]", re.IGNORECASE)
_SUBSECTION_RE = re.compile(
    r"<([a-zA-Z][\w-]*)[^>]*\bid=['\"]([^'\"]+)['\"][^>]*>", re.IGNORECASE
)
_TAG_RE = re.compile(r"<[^>]+>")


def _strip_tags(fragment: str) -> str:
    """去标签、反转义、压缩空白，得到可索引纯文本。"""
    text = _TAG_RE.sub(" ", fragment)
    text = html_module.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _split_long(text: str, max_len: int = 500) -> list[str]:
    """按句号/问号等边界切成约 200–500 字的块。"""
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    if len(text) <= max_len:
        return [text]
    chunks: list[str] = []
    buffer = ""
    for sentence in re.split(r"(?<=[。！？!?；;])", text):
        if buffer and len(buffer) + len(sentence) > max_len:
            chunks.append(buffer.strip())
            buffer = ""
        buffer += sentence
        while len(buffer) > max_len + 100:
            chunks.append(buffer[:max_len].strip())
            buffer = buffer[max_len:]
    if buffer.strip():
        chunks.append(buffer.strip())
    return chunks


class _Span:
    """把一次正则匹配包装成章节对象（供后续按 start/end 切段）。"""

    def __init__(self, chapter: str, title: str, start: int, end: int, content_end: int) -> None:
        self._chapter = chapter
        self._title = title
        self._start = start
        self._end = end
        self._content_end = content_end

    def group(self, index: int) -> str:
        return self._chapter if index == 1 else self._title

    def start(self) -> int:
        return self._start

    def end(self) -> int:
        return self._content_end


_TITLE_WINDOW = 900


def _chapter_title(document: str, match: "re.Match[str]", fallback: str) -> str:
    """章节标题：元素自身文字 → .tt → 内部标题标签 → summary → 兜底。"""
    tag_start = document.rfind("<", 0, match.start())
    tag = re.match(r"<([a-zA-Z0-9]+)", document[tag_start:]) if tag_start >= 0 else None
    name = tag.group(1).lower() if tag else ""
    if name in ("h1", "h2", "h3", "h4"):
        tag_end = document.find(">", match.end())
        close = document.find(f"</{name}>", tag_end)
        if tag_end > 0 and close > tag_end:
            text = _strip_tags(document[tag_end + 1 : close]).strip()
            if text:
                return text[:80]

    window = document[match.start() : match.start() + _TITLE_WINDOW]
    """从章节起点往后一小段里找标题：.tt 文本 → 标题标签 → summary → 兜底。"""
    tt = re.search(
        r"<span[^>]*class=['\"][^'\"]*\btt\b[^'\"]*['\"][^>]*>(.*?)</span>",
        window,
        re.IGNORECASE | re.DOTALL,
    )
    if tt:
        text = _strip_tags(tt.group(1)).strip()
        if text:
            return text[:80]
    heading = re.search(r"<h[1-4][^>]*>(.*?)</h[1-4]>", window, re.IGNORECASE | re.DOTALL)
    if heading:
        text = _strip_tags(heading.group(1)).strip()
        if text:
            return text[:80]
    summary = re.search(r"<summary[^>]*>(.*?)</summary>", window, re.IGNORECASE | re.DOTALL)
    if summary:
        text = _strip_tags(summary.group(1)).strip()
        if text:
            return text[:60]
    return fallback


def _collect_chapters(document: str) -> list:
    """按优先级找出章节节点。

    1. 任意标签上的 ``id="ch1" / "ch01"`` —— 最强信号。常见写法有四类：
       ``<h2 id="ch01">``、``<section id="ch01">``、``<details class="chapter" id="ch1">``、
       ``<div id="ch01">``，标题分别来自标签内、内部 h3 或 summary。
       放在最前面，是因为不少书的目录条目本身也是 ``<h2 id="quickref">`` 这种，
       先匹配 h2 会把目录当章节。
    2. ``<h1/h2 id="ch01|glossary|decisions|quickref">``
    3. 只有附录锚点（glossary/decisions/quickref）
    4. 任意带 id 的 h1/h2
    5. 无 id 的 h2，按出现顺序编号
    """
    chapter_hits = list(re.finditer(r"\bid=['\"](ch\d{1,2})['\"]", document, re.IGNORECASE))
    if chapter_hits:
        spans: list[tuple[int, _Span]] = []
        for match in chapter_hits:
            chapter_id = match.group(1).lower()
            spans.append(
                (
                    match.start(),
                    _Span(chapter_id, _chapter_title(document, match, chapter_id), match.start(), match.end(), match.end()),
                )
            )
        # 附录锚点只在正文之后出现时才算章节；书前目录里的 <h2 id="quickref">
        # 属于导航条目，算进来会把目录当章节
        first_chapter = min(start for start, _span in spans) if spans else 0
        appendix: list[tuple[int, _Span]] = []
        for special in ("glossary", "decisions", "quickref"):
            hit = re.search(rf"\bid=['\"]{special}['\"]", document, re.IGNORECASE)
            if hit is None or hit.start() < first_chapter:
                continue
            appendix.append(
                (
                    hit.start(),
                    _Span(special, _chapter_title(document, hit, special), hit.start(), hit.end(), hit.end()),
                )
            )
        spans.extend(appendix)
        spans.sort(key=lambda item: item[0])
        return [span for _start, span in spans]

    heading_chapters = list(_CHAPTER_RE.finditer(document))
    if heading_chapters:
        return heading_chapters

    appendix: list = []
    for special in ("glossary", "decisions", "quickref"):
        hit = re.search(rf"\bid=['\"]{special}['\"]", document, re.IGNORECASE)
        if hit is None:
            continue
        appendix.append(
            _Span(special, _chapter_title(document, hit, special), hit.start(), hit.end(), hit.end())
        )
    if appendix:
        return appendix

    generic = list(_GENERIC_CHAPTER_RE.finditer(document))
    if generic:
        return generic

    plain = list(_PLAIN_HEADING_RE.finditer(document))
    return [
        _Span(f"sec{index:02d}", _strip_tags(match.group(1)), match.start(), match.end(), match.end())
        for index, match in enumerate(plain, start=1)
    ]


def list_chapters(document: str) -> list[dict[str, str]]:
    """给前端章节导航用：``[{anchor, title}]``，标题取 h1/h2 的文本。"""
    result: list[dict[str, str]] = []
    seen: set[str] = set()
    for match in _collect_chapters(document):
        anchor = str(match.group(1)).lower()
        if anchor in seen:
            continue
        seen.add(anchor)
        title = _strip_tags(str(match.group(2))).strip()[:80]
        result.append({"anchor": anchor, "title": title})
    return result


def parse_chunks(document: str) -> tuple[list[dict[str, str]], int, list[str]]:
    """切分为 ``(chapter, anchor, title, content)`` 块，返回（块列表, 章数, 锚点列表）。

    优先按 ``chNN / glossary / decisions / quickref`` 这些约定锚点切（配套那本百科
    的深链要能对上）；切不出来时退化为「任何带 id 的 h1/h2」，再不行就按顺序给
    无 id 的 h2 编号——否则换一本书就永远导不进来。
    """
    anchors = _ANCHOR_RE.findall(document)
    chapters = _collect_chapters(document)
    if not chapters:
        # 兜底：HTML 结构不规范时按 chNN 锚点出现位置粗略切章
        # 标题优先取锚点后最近的标题标签文本，避免把后续章节内容混进标题
        chapters = []
        for match in re.finditer(
            r"\bid=['\"](ch\d{2}|glossary|decisions|quickref)['\"]", document, re.IGNORECASE
        ):
            chapter_id = match.group(1).lower()
            window = document[match.start() : match.start() + 400]
            heading = re.search(r"<h[1-3][^>]*>(.*?)</h[1-3]>", window, re.IGNORECASE | re.DOTALL)
            clean_title = _strip_tags(heading.group(1)).strip()[:80] if heading else chapter_id
            chapters.append(
                type(
                    "_ChapterMatch",
                    (),
                    {
                        "group": lambda self, index, _c=chapter_id, _t=clean_title: (
                            _c if index == 1 else _t
                        ),
                        "end": lambda self, _m=match: _m.end(),
                        "start": lambda self, _m=match: _m.start(),
                    },
                )()
            )

    chunks: list[dict[str, str]] = []
    for index, match in enumerate(chapters):
        chapter = match.group(1).lower()
        title = _strip_tags(match.group(2))[:80] or chapter
        start = match.end()
        end = chapters[index + 1].start() if index + 1 < len(chapters) else len(document)
        section = document[start:end]
        subsections = list(_SUBSECTION_RE.finditer(section))
        if subsections:
            for sub_index, sub in enumerate(subsections):
                sub_end = (
                    subsections[sub_index + 1].start()
                    if sub_index + 1 < len(subsections)
                    else len(section)
                )
                raw_anchor = sub.group(2)
                anchor = ANCHOR_MAP.get(raw_anchor, raw_anchor)
                content = _strip_tags(section[sub.start():sub_end])
                for piece in _split_long(content):
                    chunks.append(
                        {
                            "chapter": chapter,
                            "anchor": anchor,
                            "title": title,
                            "content": piece,
                        }
                    )
        else:
            for piece in _split_long(_strip_tags(section)):
                chunks.append(
                    {
                        "chapter": chapter,
                        "anchor": chapter,
                        "title": title,
                        "content": piece,
                    }
                )
    return chunks, len(chapters), anchors


def write_version_json(payload: dict[str, Any]) -> None:
    """写 version.json（DB 与文件双写，供前端只读展示）。"""
    VERSION_JSON.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _version_payload(
    version: str,
    file_name: str,
    digest: str,
    source_url: str | None,
    chapter_count: int,
    anchors: list[str],
    imported_at: str,
) -> dict[str, Any]:
    """组装 version.json 内容。"""
    return {
        "version": version,
        "source_url": source_url or DEFAULT_SOURCE_URL,
        "imported_at": imported_at,
        "sha256": digest,
        "chapter_count": chapter_count,
        "anchors": anchors,
    }


def _rebuild_fts(conn: sqlite3.Connection, document: str) -> None:
    """清空并按 50 块一批重建索引。"""
    repo = EncyclopediaRepo(conn)
    chunks, _count, _anchors = parse_chunks(document)
    with write_transaction(conn):
        repo.clear_fts()
        for start in range(0, len(chunks), 50):
            repo.insert_chunks(chunks[start:start + 50])


MAX_IMPORT_BYTES = 20 * 1024 * 1024



def _pick_probe(document: str) -> str:
    """从正文里取一个 3~8 字的中文片段，作为检索探针。

    原来的冒烟验证写死了「辅食」必须命中 ch05——那只对某一本书成立。
    换一本百科（章节 id 不同、内容不同）就会被误判成导入失败。
    """
    text = re.sub(r"<[^>]+>", " ", document)
    match = re.search(r"[\u4e00-\u9fa5]{3,8}", text)
    return match.group(0) if match else ""


def _smoke_check(repo: "EncyclopediaRepo", document: str, chapter_count: int) -> tuple[bool, str]:
    """导入后的自检：切出章节、索引非空、探针能搜到。

    探针必须取自**已进入索引的正文**，否则像「育儿百科」这种只出现在 <title>/
    <h1> 里的词根本不在索引中，会把正常导入判成失败。
    """
    if chapter_count <= 0:
        return False, "没有切出任何章节，请确认 HTML 用 <h2> 分章"
    if repo.fts_count() <= 0:
        return False, "全文索引为空，可能是正文没有可索引文本"

    sample = repo.conn.execute(
        f"SELECT content FROM {repo.FTS_TABLE} WHERE content <> '' LIMIT 1"
    ).fetchone()
    probe = _pick_probe(str(sample[0])) if sample else ""
    if not probe:
        return True, ""

    _hits, total = repo.search(probe, limit=1)
    if total <= 0:
        return False, f"检索「{probe}」没有命中任何内容"
    return True, probe


def import_encyclopedia(
    conn: sqlite3.Connection,
    html_path: str | Path,
    source_url: str | None = None,
    allow_outside: bool = False,
) -> dict[str, Any]:
    """导入一个 HTML 版本：留档 → 建索引 → 切指针 → 冒烟验证（失败回滚）。

    ``allow_outside=False``（网页导入走这里）时只允许读取 ``incoming/`` 下的文件：
    否则调用方传一个绝对路径就能读走容器里的任意文件，再把内容发布到 /encyclopedia。
    命令行导入由本机主人执行，可以传 ``allow_outside=True``。
    """
    if allow_outside:
        path = Path(html_path)
    else:
        name = Path(html_path).name
        if Path(html_path).is_absolute() or "/" in str(html_path) or "\\" in str(html_path):
            raise ApiError(CODE_VALIDATION, "只接受 incoming/ 目录下的文件名，不接受路径")
        path = (INCOMING_DIR / name).resolve()
        try:
            path.relative_to(INCOMING_DIR.resolve())
        except ValueError as exc:
            raise ApiError(CODE_VALIDATION, "文件路径越界") from exc
    if path.suffix.lower() not in {".html", ".htm"}:
        raise ApiError(CODE_VALIDATION, "只支持 .html / .htm 文件")
    if path.exists() and path.stat().st_size > MAX_IMPORT_BYTES:
        raise ApiError(CODE_VALIDATION, "文件超过 20MB，请先精简再导入")
    if not path.exists():
        raise ApiError(CODE_NOT_FOUND, f"待导入 HTML 不存在：{path}")

    document = path.read_text(encoding="utf-8", errors="replace")
    digest = sha256_file(path)
    repo = EncyclopediaRepo(conn)
    existing = repo.get_version_by_sha(digest)
    if existing is not None:
        # 幂等：内容完全一致则只把指针切回该版本，不重复切块
        version_dir = VERSIONS_DIR / existing["version"]
        archived = version_dir / f"{existing['version']}.html"
        if archived.exists():
            shutil.copyfile(archived, CURRENT_HTML)
        with write_transaction(conn):
            repo.set_current(int(existing["id"]))
        write_version_json(
            _version_payload(
                existing["version"],
                existing["file_name"],
                digest,
                existing.get("source_url"),
                int(existing["chapter_count"]),
                [],
                existing.get("imported_at") or now_datetime_str(),
            )
        )
        smoke = "ok" if repo.fts_count() > 0 else "degraded"
        return {
            "version": existing["version"],
            "chapter_count": int(existing["chapter_count"]),
            "smoke_test": smoke,
            "reused": True,
        }

    previous = repo.current_version()
    previous_document = ""
    if previous is not None:
        previous_file = VERSIONS_DIR / previous["version"] / previous["file_name"]
        if previous_file.exists():
            previous_document = previous_file.read_text(encoding="utf-8", errors="replace")

    version = "v" + datetime.now().strftime("%Y%m%d_%H%M%S")
    file_name = f"{version}.html"
    version_dir = VERSIONS_DIR / version
    version_dir.mkdir(parents=True, exist_ok=True)
    archived = version_dir / file_name
    archived.write_text(document, encoding="utf-8")

    chunks, chapter_count, anchors = parse_chunks(document)
    if not chunks:
        raise ApiError(CODE_INTERNAL, "未能从 HTML 中切出任何章节，导入中止")

    with write_transaction(conn):
        repo.clear_fts()
        for start in range(0, len(chunks), 50):
            repo.insert_chunks(chunks[start:start + 50])

    imported_at = now_datetime_str()
    with write_transaction(conn):
        new_id = repo.add_version(
            {
                "version": version,
                "file_name": file_name,
                "sha256": digest,
                "source_url": source_url or DEFAULT_SOURCE_URL,
                "chapter_count": chapter_count,
                "is_current": 0,
                "imported_at": imported_at,
            }
        )
        repo.set_current(new_id)

    shutil.copyfile(archived, CURRENT_HTML)
    write_version_json(
        _version_payload(
            version, file_name, digest, source_url, chapter_count, anchors, imported_at
        )
    )

    # 冒烟验证：章节切分、索引非空、探针可检索；失败则回滚到上一版本
    smoke_ok, smoke_detail = _smoke_check(repo, document, chapter_count)
    if not smoke_ok:
        with write_transaction(conn):
            if previous is not None:
                repo.set_current(int(previous["id"]))
            else:
                conn.execute(
                    "UPDATE encyclopedia_versions SET is_current = 0 WHERE id = ?",
                    (new_id,),
                )
            conn.execute("DELETE FROM encyclopedia_versions WHERE id = ?", (new_id,))
        if previous_document:
            _rebuild_fts(conn, previous_document)
        if previous is not None:
            previous_file = VERSIONS_DIR / previous["version"] / previous["file_name"]
            if previous_file.exists():
                shutil.copyfile(previous_file, CURRENT_HTML)
            write_version_json(
                _version_payload(
                    previous["version"],
                    previous["file_name"],
                    previous["sha256"],
                    previous.get("source_url"),
                    int(previous["chapter_count"]),
                    [],
                    previous.get("imported_at") or now_datetime_str(),
                )
            )
        else:
            CURRENT_HTML.unlink(missing_ok=True)
            VERSION_JSON.unlink(missing_ok=True)
        raise ApiError(
            CODE_INTERNAL,
            f"冒烟验证失败：{smoke_detail}，已回滚到上一版本",
        )

    return {
        "version": version,
        "chapter_count": chapter_count,
        "smoke_test": "ok",
        "reused": False,
    }


def main() -> None:
    """CLI 入口：python -m app.scripts.import_encyclopedia <path>。"""
    import argparse
    import sys

    from app.db.connection import db_connection

    parser = argparse.ArgumentParser(description="导入育儿百科自包含 HTML")
    parser.add_argument("html_path", help=f"HTML 路径（相对路径视为 {INCOMING_DIR} 下）")
    parser.add_argument("--source-url", default=None, help="版权来源 URL")
    args = parser.parse_args()
    with db_connection() as conn:
        result = import_encyclopedia(conn, args.html_path, args.source_url)
    print(f"导入完成：{result['version']}，{result['chapter_count']} 章，冒烟 {result['smoke_test']}")
    sys.exit(0)


__all__ = [
    "ANCHOR_MAP",
    "import_encyclopedia",
    "list_chapters",
    "parse_chunks",
    "write_version_json",
]
