"""
Glean（拾灵）阅读高亮与批注模块 —— 后端服务

职责（业务逻辑层）：
    - SQLite 数据持久化与建表
    - 入参校验（颜色枚举、偏移量区间、批注长度）
    - REST API 编排（创建 / 列表 / 更新批注 / 删除）
    - 托管前端单页静态资源

启动方式：
    pip install -r requirements.txt
    uvicorn main:app --reload --port 8000
    浏览器打开 http://127.0.0.1:8000/
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

# --------------------------------------------------------------------------- #
# 常量与路径配置
# --------------------------------------------------------------------------- #

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "glean_highlights.db"
STATIC_DIR = BASE_DIR / "static"

ALLOWED_COLORS: tuple[str, ...] = ("yellow", "green", "blue", "pink")
MAX_NOTE_LENGTH = 500

Color = Literal["yellow", "green", "blue", "pink"]


# --------------------------------------------------------------------------- #
# 数据存储层（SQLite）
# --------------------------------------------------------------------------- #

@contextmanager
def get_db():
    """获取一个自动提交/回滚/关闭的 SQLite 连接。"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """初始化数据库表结构（幂等）。"""
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS highlights (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_id     TEXT    NOT NULL,
                start_offset INTEGER NOT NULL,
                end_offset   INTEGER NOT NULL,
                color        TEXT    NOT NULL,
                note         TEXT,
                created_at   TEXT    NOT NULL,
                updated_at   TEXT    NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_highlights_entry_id "
            "ON highlights (entry_id)"
        )


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "entry_id": row["entry_id"],
        "start_offset": row["start_offset"],
        "end_offset": row["end_offset"],
        "color": row["color"],
        "note": row["note"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


# --------------------------------------------------------------------------- #
# Pydantic 模型（请求校验 / 响应序列化）
# --------------------------------------------------------------------------- #

class HighlightCreate(BaseModel):
    """创建高亮的请求体。"""

    entry_id: str = Field(..., min_length=1, description="条目 ID，不可为空")
    start_offset: int = Field(..., ge=0, description="高亮起始偏移量，非负整数")
    end_offset: int = Field(..., ge=0, description="高亮结束偏移量，非负整数")
    color: Color = Field(..., description="高亮颜色：yellow / green / blue / pink")
    note: Optional[str] = Field(
        default=None, max_length=MAX_NOTE_LENGTH, description="批注文字，最长 500 字符"
    )

    @model_validator(mode="after")
    def validate_offsets(self) -> "HighlightCreate":
        if self.start_offset >= self.end_offset:
            raise ValueError("start_offset 必须小于 end_offset")
        if self.note is not None:
            self.note = self.note.strip() or None
        return self


class HighlightUpdate(BaseModel):
    """更新批注的请求体（仅允许修改批注文字）。"""

    note: Optional[str] = Field(
        default=None, max_length=MAX_NOTE_LENGTH, description="新的批注文字，最长 500 字符；传空串可清除批注"
    )

    @model_validator(mode="after")
    def normalize_note(self) -> "HighlightUpdate":
        if self.note is not None:
            self.note = self.note.strip() or None
        return self


class HighlightOut(BaseModel):
    """高亮的响应体。"""

    id: int
    entry_id: str
    start_offset: int
    end_offset: int
    color: str
    note: Optional[str]
    created_at: str
    updated_at: str


# --------------------------------------------------------------------------- #
# FastAPI 应用与 API 编排
# --------------------------------------------------------------------------- #

app = FastAPI(
    title="Glean 阅读高亮与批注 API",
    version="1.0.0",
    description="对 RSS 条目正文创建高亮区间与批注，支持按条目查询、更新批注与删除。",
)

init_db()


@app.post(
    "/api/highlights",
    response_model=HighlightOut,
    status_code=201,
    summary="创建高亮",
)
def create_highlight(payload: HighlightCreate) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    with get_db() as conn:
        cursor = conn.execute(
            """
            INSERT INTO highlights
                (entry_id, start_offset, end_offset, color, note, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.entry_id,
                payload.start_offset,
                payload.end_offset,
                payload.color,
                payload.note,
                now,
                now,
            ),
        )
        row = conn.execute(
            "SELECT * FROM highlights WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    return row_to_dict(row)


@app.get(
    "/api/highlights",
    response_model=list[HighlightOut],
    summary="按 entry_id 查询某条目下的全部高亮",
)
def list_highlights(
    entry_id: str = Query(..., min_length=1, description="条目 ID"),
) -> list[dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT * FROM highlights
            WHERE entry_id = ?
            ORDER BY start_offset ASC, id ASC
            """,
            (entry_id,),
        ).fetchall()
    return [row_to_dict(r) for r in rows]


@app.put(
    "/api/highlights/{highlight_id}",
    response_model=HighlightOut,
    summary="更新指定高亮的批注",
)
def update_highlight(
    highlight_id: int, payload: HighlightUpdate
) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM highlights WHERE id = ?", (highlight_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="高亮不存在")
        conn.execute(
            "UPDATE highlights SET note = ?, updated_at = ? WHERE id = ?",
            (payload.note, now, highlight_id),
        )
        row = conn.execute(
            "SELECT * FROM highlights WHERE id = ?", (highlight_id,)
        ).fetchone()
    return row_to_dict(row)


@app.delete(
    "/api/highlights/{highlight_id}",
    status_code=204,
    summary="删除指定高亮",
)
def delete_highlight(highlight_id: int) -> Response:
    with get_db() as conn:
        row = conn.execute(
            "SELECT id FROM highlights WHERE id = ?", (highlight_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="高亮不存在")
        conn.execute("DELETE FROM highlights WHERE id = ?", (highlight_id,))
    return Response(status_code=204)


# --------------------------------------------------------------------------- #
# 前端单页托管
# --------------------------------------------------------------------------- #

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)
