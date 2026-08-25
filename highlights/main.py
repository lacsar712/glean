"""Glean 阅读高亮与批注 —— 业务逻辑层（校验、存储、REST API 编排）。"""
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator, model_validator

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "highlights.db"

ALLOWED_COLORS = {"yellow", "green", "blue", "pink"}
NOTE_MAX_LEN = 500

app = FastAPI(title="Glean Highlights")


# ---------- 存储层 ----------
def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with closing(get_conn()) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS highlights (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_id      TEXT    NOT NULL,
                start_offset  INTEGER NOT NULL,
                end_offset    INTEGER NOT NULL,
                color         TEXT    NOT NULL,
                note          TEXT    NOT NULL DEFAULT '',
                created_at    TEXT    NOT NULL DEFAULT (datetime('now')),
                updated_at    TEXT    NOT NULL DEFAULT (datetime('now')),
                CHECK (start_offset >= 0 AND end_offset >= 0),
                CHECK (start_offset < end_offset),
                CHECK (length(note) <= 500)
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_highlights_entry ON highlights(entry_id)"
        )
        conn.commit()


def row_to_dict(row: sqlite3.Row) -> dict:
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


# ---------- 校验模型 ----------
class HighlightCreate(BaseModel):
    entry_id: str = Field(min_length=1, max_length=200)
    start_offset: int = Field(ge=0)
    end_offset: int = Field(ge=0)
    color: str
    note: Optional[str] = Field(default=None, max_length=NOTE_MAX_LEN)

    @field_validator("color")
    @classmethod
    def check_color(cls, v: str) -> str:
        if v not in ALLOWED_COLORS:
            raise ValueError(f"color 仅允许: {sorted(ALLOWED_COLORS)}")
        return v

    @model_validator(mode="after")
    def check_offsets(self):
        if self.start_offset >= self.end_offset:
            raise ValueError("start_offset 必须小于 end_offset")
        return self


class HighlightUpdate(BaseModel):
    note: Optional[str] = Field(default=None, max_length=NOTE_MAX_LEN)
    color: Optional[str] = None

    @field_validator("color")
    @classmethod
    def check_color(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ALLOWED_COLORS:
            raise ValueError(f"color 仅允许: {sorted(ALLOWED_COLORS)}")
        return v


# ---------- REST API ----------
@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.post("/api/highlights", status_code=201)
def create_highlight(payload: HighlightCreate) -> dict:
    with closing(get_conn()) as conn:
        cur = conn.execute(
            """
            INSERT INTO highlights (entry_id, start_offset, end_offset, color, note)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                payload.entry_id,
                payload.start_offset,
                payload.end_offset,
                payload.color,
                payload.note or "",
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM highlights WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
    return row_to_dict(row)


@app.get("/api/highlights")
def list_highlights(entry_id: str = Query(min_length=1)) -> list[dict]:
    with closing(get_conn()) as conn:
        rows = conn.execute(
            """
            SELECT * FROM highlights
            WHERE entry_id = ?
            ORDER BY start_offset ASC, id ASC
            """,
            (entry_id,),
        ).fetchall()
    return [row_to_dict(r) for r in rows]


@app.patch("/api/highlights/{highlight_id}")
def update_highlight(highlight_id: int, payload: HighlightUpdate) -> dict:
    fields, params = [], []
    if payload.note is not None:
        fields.append("note = ?")
        params.append(payload.note)
    if payload.color is not None:
        fields.append("color = ?")
        params.append(payload.color)
    if not fields:
        raise HTTPException(status_code=400, detail="没有需要更新的字段")

    fields.append("updated_at = datetime('now')")
    params.append(highlight_id)

    with closing(get_conn()) as conn:
        cur = conn.execute(
            f"UPDATE highlights SET {', '.join(fields)} WHERE id = ?", params
        )
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="高亮不存在")
        row = conn.execute(
            "SELECT * FROM highlights WHERE id = ?", (highlight_id,)
        ).fetchone()
    return row_to_dict(row)


@app.delete("/api/highlights/{highlight_id}", status_code=204)
def delete_highlight(highlight_id: int) -> None:
    with closing(get_conn()) as conn:
        cur = conn.execute("DELETE FROM highlights WHERE id = ?", (highlight_id,))
        conn.commit()
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="高亮不存在")


# ---------- 前端页面 ----------
@app.get("/")
def index() -> FileResponse:
    return FileResponse(BASE_DIR / "static" / "index.html")


app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
