import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "highlights.db"

ALLOWED_COLORS = {"yellow", "green", "blue", "pink"}
MAX_NOTE_LENGTH = 500


class ColorEnum(str, Enum):
    yellow = "yellow"
    green = "green"
    blue = "blue"
    pink = "pink"


class HighlightCreate(BaseModel):
    entry_id: str = Field(..., min_length=1, description="所属条目 ID")
    start_offset: int = Field(..., ge=0, description="起始偏移量，非负整数")
    end_offset: int = Field(..., ge=0, description="结束偏移量，非负整数")
    color: ColorEnum
    note: Optional[str] = Field(default=None, max_length=MAX_NOTE_LENGTH)

    @field_validator("end_offset")
    @classmethod
    def end_must_be_after_start(cls, v: int, info) -> int:
        start = info.data.get("start_offset")
        if start is not None and v <= start:
            raise ValueError("end_offset 必须大于 start_offset")
        return v

    @field_validator("note")
    @classmethod
    def strip_note(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None


class HighlightUpdate(BaseModel):
    note: Optional[str] = Field(default=None, max_length=MAX_NOTE_LENGTH)

    @field_validator("note")
    @classmethod
    def strip_note(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None


class HighlightOut(BaseModel):
    id: int
    entry_id: str
    start_offset: int
    end_offset: int
    color: str
    note: Optional[str]
    created_at: str
    updated_at: str


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS highlights (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_id TEXT NOT NULL,
                start_offset INTEGER NOT NULL,
                end_offset INTEGER NOT NULL,
                color TEXT NOT NULL,
                note TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_highlights_entry_id ON highlights(entry_id)"
        )


@contextmanager
def get_conn():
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


def row_to_out(row: sqlite3.Row) -> HighlightOut:
    return HighlightOut(
        id=row["id"],
        entry_id=row["entry_id"],
        start_offset=row["start_offset"],
        end_offset=row["end_offset"],
        color=row["color"],
        note=row["note"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


app = FastAPI(title="Glean Highlights API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/")
def index():
    return FileResponse(BASE_DIR / "index.html")


@app.post("/api/highlights", response_model=HighlightOut, status_code=201)
def create_highlight(payload: HighlightCreate) -> HighlightOut:
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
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
                payload.color.value,
                payload.note,
                now,
                now,
            ),
        )
        new_id = cursor.lastrowid
        row = conn.execute(
            "SELECT * FROM highlights WHERE id = ?", (new_id,)
        ).fetchone()
    return row_to_out(row)


@app.get("/api/highlights", response_model=List[HighlightOut])
def list_highlights(entry_id: str = Query(..., min_length=1)) -> List[HighlightOut]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM highlights WHERE entry_id = ? ORDER BY start_offset ASC, id ASC",
            (entry_id,),
        ).fetchall()
    return [row_to_out(r) for r in rows]


@app.patch("/api/highlights/{highlight_id}", response_model=HighlightOut)
def update_highlight(highlight_id: int, payload: HighlightUpdate) -> HighlightOut:
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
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
    return row_to_out(row)


@app.delete("/api/highlights/{highlight_id}", status_code=204)
def delete_highlight(highlight_id: int) -> None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM highlights WHERE id = ?", (highlight_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="高亮不存在")
        conn.execute("DELETE FROM highlights WHERE id = ?", (highlight_id,))
