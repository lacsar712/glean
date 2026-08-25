"""Glean 阅读高亮与批注 —— 业务逻辑层。

本文件仅负责：数据校验、SQLite 持久化、REST API 编排。
界面展示/交互全部放在 index.html，二者互不混入。

启动：
    uvicorn app:app --reload
默认在 http://127.0.0.1:8000 提供 API，并把 index.html 挂在根路径 "/"。
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from enum import Enum
from typing import Iterator, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator, model_validator

# --------------------------------------------------------------------------- #
# 常量与路径
# --------------------------------------------------------------------------- #
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "highlights.db")
INDEX_HTML = os.path.join(BASE_DIR, "index.html")

ALLOWED_COLORS = {"yellow", "green", "blue", "pink"}
NOTE_MAX_LEN = 500


class Color(str, Enum):
    yellow = "yellow"
    green = "green"
    blue = "blue"
    pink = "pink"


# --------------------------------------------------------------------------- #
# 数据库
# --------------------------------------------------------------------------- #
def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS highlights (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_id     TEXT    NOT NULL,
                start_offset INTEGER NOT NULL,
                end_offset   INTEGER NOT NULL,
                color        TEXT    NOT NULL,
                note         TEXT,
                created_at   TEXT    NOT NULL DEFAULT (datetime('now')),
                updated_at   TEXT    NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_highlights_entry_id ON highlights(entry_id)"
        )
        conn.commit()


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def _row_to_dict(row: sqlite3.Row) -> dict:
    return {k: row[k] for k in row.keys()}


# --------------------------------------------------------------------------- #
# Pydantic 校验模型
# --------------------------------------------------------------------------- #
class HighlightCreate(BaseModel):
    entry_id: str = Field(..., min_length=1, max_length=255)
    start_offset: int = Field(..., ge=0)
    end_offset: int = Field(..., ge=0)
    color: Color
    note: Optional[str] = Field(default=None, max_length=NOTE_MAX_LEN)

    @field_validator("entry_id")
    @classmethod
    def _strip_entry_id(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("entry_id 不能为空")
        return v

    @model_validator(mode="after")
    def _check_offsets(self) -> "HighlightCreate":
        if self.start_offset >= self.end_offset:
            raise ValueError("start_offset 必须小于 end_offset")
        return self


class HighlightUpdate(BaseModel):
    """仅用于更新批注文字。"""

    note: Optional[str] = Field(default=None, max_length=NOTE_MAX_LEN)


class Highlight(BaseModel):
    id: int
    entry_id: str
    start_offset: int
    end_offset: int
    color: str
    note: Optional[str]
    created_at: str
    updated_at: str


# --------------------------------------------------------------------------- #
# 业务操作（存储编排）
# --------------------------------------------------------------------------- #
def create_highlight(payload: HighlightCreate) -> dict:
    with _connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO highlights (entry_id, start_offset, end_offset, color, note)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                payload.entry_id,
                payload.start_offset,
                payload.end_offset,
                payload.color.value,
                payload.note,
            ),
        )
        conn.commit()
        new_id = cur.lastrowid
    return get_highlight(new_id)


def list_highlights(entry_id: str) -> List[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM highlights WHERE entry_id = ? ORDER BY start_offset ASC, id ASC",
            (entry_id,),
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


def get_highlight(highlight_id: int) -> dict:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM highlights WHERE id = ?", (highlight_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="高亮不存在")
    return _row_to_dict(row)


def update_note(highlight_id: int, payload: HighlightUpdate) -> dict:
    get_highlight(highlight_id)  # 触发 404
    with _connect() as conn:
        conn.execute(
            "UPDATE highlights SET note = ?, updated_at = datetime('now') WHERE id = ?",
            (payload.note, highlight_id),
        )
        conn.commit()
    return get_highlight(highlight_id)


def delete_highlight(highlight_id: int) -> None:
    with _connect() as conn:
        cur = conn.execute("DELETE FROM highlights WHERE id = ?", (highlight_id,))
        conn.commit()
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="高亮不存在")


# --------------------------------------------------------------------------- #
# FastAPI 应用与路由
# --------------------------------------------------------------------------- #
app = FastAPI(title="Glean 阅读高亮与批注 API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    init_db()


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(INDEX_HTML)


@app.get("/app.js", include_in_schema=False)
def app_js() -> FileResponse:
    return FileResponse(os.path.join(BASE_DIR, "app.js"), media_type="application/javascript")


@app.post("/api/highlights", response_model=Highlight, status_code=201)
def api_create(payload: HighlightCreate) -> dict:
    return create_highlight(payload)


@app.get("/api/highlights", response_model=List[Highlight])
def api_list(entry_id: str) -> List[dict]:
    return list_highlights(entry_id)


@app.patch("/api/highlights/{highlight_id}", response_model=Highlight)
def api_update(highlight_id: int, payload: HighlightUpdate) -> dict:
    return update_note(highlight_id, payload)


@app.delete("/api/highlights/{highlight_id}", status_code=204)
def api_delete(highlight_id: int) -> None:
    delete_highlight(highlight_id)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
