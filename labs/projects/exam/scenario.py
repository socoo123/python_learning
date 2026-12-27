"""一场固定的历史考试。身份、题目和评分标准只读，业务记录存入 SQLite。"""

import os
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

OPEN = datetime(2026, 9, 1, 1, tzinfo=UTC)
CLOSE = OPEN + timedelta(hours=1)
DURATION = timedelta(minutes=30)
STUDENTS = ("s1", "s2")
TEACHERS = ("t1", "t2")
ACTORS = (*STUDENTS, *TEACHERS, "admin")
PAPER = {
    "single": {
        "text": "公元前 221 年完成统一的是哪个诸侯国？",
        "choices": {"A": "齐", "B": "秦", "C": "楚"},
        "max": 20,
    },
    "multi": {
        "text": "秦统一后推行了哪些措施？",
        "choices": {"A": "统一度量衡", "B": "科举取士", "C": "统一文字"},
        "max": 30,
    },
    "essay": {"text": "任选一项统一措施，解释它如何影响跨地区治理。", "max": 50},
}


def require(*allowed: str) -> Callable[..., str]:
    def identify(x_actor: str | None = Header(default=None)) -> str:
        if x_actor not in ACTORS:
            raise HTTPException(401, "请提供本地演示身份")
        if x_actor not in allowed:
            raise HTTPException(403, "角色不符")
        return x_actor

    return identify


Student = Annotated[str, Depends(require(*STUDENTS))]
Teacher = Annotated[str, Depends(require(*TEACHERS))]
Admin = Annotated[str, Depends(require("admin"))]
Option = Literal["A", "B", "C"]


class Answers(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    single: Option
    multi: list[Option] = Field(min_length=1, max_length=3)
    essay: str = Field(min_length=1, max_length=2000)

    @field_validator("multi")
    @classmethod
    def normalize(cls, options: list[Option]) -> list[Option]:
        if len(options) != len(set(options)):
            raise ValueError("多选不能重复")
        return sorted(options)

    def automatic(self) -> int:
        single = PAPER["single"]["max"] if self.single == "B" else 0
        multi = PAPER["multi"]["max"] if self.multi == ["A", "C"] else 0
        return single + multi


class Mark(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    points: int = Field(strict=True, ge=0, le=PAPER["essay"]["max"])
    feedback: str = Field(min_length=1, max_length=500)


Clock = Callable[[], datetime]


def demo_clock() -> datetime:
    frozen = os.getenv("EXAM_NOW")
    return datetime.fromisoformat(frozen) if frozen else datetime.now(UTC)


class Exam:
    def __init__(self, db_path: str | Path | None, clock: Clock):
        self.path = db_path or os.getenv("EXAM_DB", "exam.sqlite3")
        self.clock = clock
        with self.connect(write=True) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS attempts (
                    student TEXT PRIMARY KEY, started_at TEXT NOT NULL,
                    submitted_at TEXT, answers TEXT, automatic INTEGER,
                    points INTEGER CHECK(points BETWEEN 0 AND 50), teacher TEXT, feedback TEXT
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS publication (
                    id INTEGER PRIMARY KEY CHECK(id = 1), published_at TEXT NOT NULL
                )
            """)

    def now(self) -> datetime:
        instant = self.clock()
        if instant.utcoffset() is None:
            raise ValueError("考试时钟必须带时区")
        return instant.astimezone(UTC)

    @contextmanager
    def connect(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        # 一次请求一个连接。先取得写权，再读取业务前置条件；退出时提交或回滚，最后关闭。
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db


def published(db: sqlite3.Connection) -> bool:
    return db.execute("SELECT 1 FROM publication").fetchone() is not None


def require_grading(db: sqlite3.Connection, now: datetime) -> None:
    if now < CLOSE or published(db):
        raise HTTPException(409, "当前不在批改期")
