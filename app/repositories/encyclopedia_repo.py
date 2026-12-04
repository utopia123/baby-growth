"""百科版本与 FTS5 检索（DESIGN §7.11）。"""

from __future__ import annotations

import html
from typing import Any, Mapping

from app.repositories.base import BaseRepo


def _fts_phrase(query: str) -> str:
    """把用户输入包装成 FTS5 双引号短语，转义内部双引号（trigram/unicode61 均适用）。"""
    cleaned = query.strip().replace('"', '""')
    return f'"{cleaned}"'


def _needs_like_fallback(query: str) -> bool:
    """trigram 分词器只索引 3 字符连续片段：不足 3 字（如“辅食”）须用 LIKE 兜底。"""
    return len(query.strip()) < 3


def _short_query_snippet(content: str, query: str) -> str:
    """短查询的 LIKE 兜底高亮片段（snippet() 在无 MATCH 上下文时不可用）。"""
    text = content or ""
    needle = query.strip()
    position = text.find(needle)
    if position < 0:
        return html.escape(text[:60])
    start = max(0, position - 24)
    end = min(len(text), position + len(needle) + 24)
    before = html.escape(text[start:position])
    marked = f"<mark>{html.escape(needle)}</mark>"
    after = html.escape(text[position + len(needle):end])
    return ("…" if start > 0 else "") + before + marked + after + ("…" if end < len(text) else "")


class EncyclopediaRepo(BaseRepo):
    """百科 Repository：只读业务表，独占管理 encyclopedia_fts。"""

    TABLE = "encyclopedia_versions"
    FTS_TABLE = "encyclopedia_fts"

    def current_version(self) -> dict[str, Any] | None:
        """读取当前生效版本（is_current=1 由部分唯一索引保证至多一条）。"""
        row = self.conn.execute(
            f"SELECT * FROM {self.TABLE} WHERE is_current = 1 LIMIT 1"
        ).fetchone()
        return dict(row) if row is not None else None

    def get_version(self, version: str) -> dict[str, Any] | None:
        """按版本号读取。"""
        row = self.conn.execute(
            f"SELECT * FROM {self.TABLE} WHERE version = ?", (version,)
        ).fetchone()
        return dict(row) if row is not None else None

    def get_version_by_sha(self, sha256: str) -> dict[str, Any] | None:
        """按内容哈希读取（重复导入幂等判定）。"""
        row = self.conn.execute(
            f"SELECT * FROM {self.TABLE} WHERE sha256 = ? ORDER BY id DESC LIMIT 1",
            (sha256,),
        ).fetchone()
        return dict(row) if row is not None else None

    def list_versions(self) -> list[dict[str, Any]]:
        """按导入时间倒序列出全部版本。"""
        rows = self.conn.execute(
            f"SELECT * FROM {self.TABLE} ORDER BY imported_at DESC, id DESC"
        ).fetchall()
        return [dict(row) for row in rows]

    def add_version(self, data: Mapping[str, Any]) -> int:
        """新增版本记录，返回主键。"""
        return self.insert(self.TABLE, data)

    def set_current(self, version_id: int) -> None:
        """原子切换指针：先全部清零，再把目标置 1。"""
        self.conn.execute(f"UPDATE {self.TABLE} SET is_current = 0")
        self.conn.execute(
            f"UPDATE {self.TABLE} SET is_current = 1 WHERE id = ?", (version_id,)
        )

    def previous_version(self) -> dict[str, Any] | None:
        """按 id 找当前版本之前的最近一条版本。"""
        current = self.current_version()
        if current is None:
            return None
        row = self.conn.execute(
            f"SELECT * FROM {self.TABLE} WHERE id < ? ORDER BY id DESC LIMIT 1",
            (current["id"],),
        ).fetchone()
        return dict(row) if row is not None else None

    def clear_fts(self) -> None:
        """清空 FTS5 索引（DELETE ALL）。"""
        self.conn.execute(f"DELETE FROM {self.FTS_TABLE}")

    def insert_chunks(self, chunks: list[Mapping[str, Any]]) -> None:
        """批量写入切块（调用方按 50 块分包并控制事务）。"""
        for chunk in chunks:
            self.conn.execute(
                f"INSERT INTO {self.FTS_TABLE}(chapter, anchor, title, content) "
                "VALUES (?, ?, ?, ?)",
                (
                    chunk.get("chapter", ""),
                    chunk.get("anchor", ""),
                    chunk.get("title", ""),
                    chunk.get("content", ""),
                ),
            )

    def search(self, query: str, limit: int = 20) -> tuple[list[dict[str, Any]], int]:
        """FTS5 检索；返回（命中列表, 总数）。snippet 用 <mark> 标记命中词。"""
        if _needs_like_fallback(query):
            pattern = f"%{query.strip()}%"
            rows = self.conn.execute(
                f"SELECT chapter, anchor, title, content FROM {self.FTS_TABLE} "
                "WHERE content LIKE ? OR title LIKE ? ORDER BY chapter ASC LIMIT ?",
                (pattern, pattern, limit),
            ).fetchall()
            count_row = self.conn.execute(
                f"SELECT COUNT(*) FROM {self.FTS_TABLE} "
                "WHERE content LIKE ? OR title LIKE ?",
                (pattern, pattern),
            ).fetchone()
            hits = [
                {
                    "chapter": row["chapter"],
                    "anchor": row["anchor"],
                    "title": row["title"],
                    "snippet": _short_query_snippet(row["content"], query),
                }
                for row in rows
            ]
            return hits, int(count_row[0]) if count_row else 0

        phrase = _fts_phrase(query)
        rows = self.conn.execute(
            f"SELECT chapter, anchor, title, "
            f"snippet({self.FTS_TABLE}, 3, '<mark>', '</mark>', '…', 24) AS snippet "
            f"FROM {self.FTS_TABLE} WHERE {self.FTS_TABLE} MATCH ? "
            "ORDER BY chapter ASC LIMIT ?",
            (phrase, limit),
        ).fetchall()
        count_row = self.conn.execute(
            f"SELECT COUNT(*) FROM {self.FTS_TABLE} WHERE {self.FTS_TABLE} MATCH ?",
            (phrase,),
        ).fetchone()
        return [dict(row) for row in rows], int(count_row[0]) if count_row else 0

    def match_chapter(self, query: str, chapter: str) -> bool:
        """冒烟验证：某查询是否命中指定章节（如“辅食”→ ch05）。"""
        if _needs_like_fallback(query):
            pattern = f"%{query.strip()}%"
            row = self.conn.execute(
                f"SELECT 1 FROM {self.FTS_TABLE} "
                "WHERE chapter = ? AND (content LIKE ? OR title LIKE ?) LIMIT 1",
                (chapter, pattern, pattern),
            ).fetchone()
            return row is not None
        phrase = _fts_phrase(query)
        row = self.conn.execute(
            f"SELECT 1 FROM {self.FTS_TABLE} "
            f"WHERE {self.FTS_TABLE} MATCH ? AND chapter = ? LIMIT 1",
            (phrase, chapter),
        ).fetchone()
        return row is not None

    def fts_count(self) -> int:
        """返回当前索引块数。"""
        row = self.conn.execute(f"SELECT COUNT(*) FROM {self.FTS_TABLE}").fetchone()
        return int(row[0]) if row else 0
