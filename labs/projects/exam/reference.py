"""一人一份答卷；交卷可重放，人工题只允许首位批改者落笔。"""

from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException

from labs.projects.exam.queries import read_api
from labs.projects.exam.scenario import (
    CLOSE, DURATION, OPEN, PAPER, Admin, Answers, Clock, Exam, Mark, Student, Teacher,
    demo_clock, published, require_grading,
)


def deadline(started_at: datetime) -> datetime:
    return min(started_at + DURATION, CLOSE)


def create_app(db_path: str | Path | None = None, clock: Clock = demo_clock) -> FastAPI:
    exam = Exam(db_path, clock)
    app = read_api(exam)

    @app.post("/start")
    def start(actor: Student):
        with exam.connect(write=True) as db:
            now = exam.now()
            if not OPEN <= now < CLOSE or published(db):
                raise HTTPException(409, "考试不开放")
            db.execute("""
                INSERT INTO attempts(student, started_at) VALUES (?, ?)
                ON CONFLICT(student) DO NOTHING
            """, (actor, now.isoformat()))
            row = db.execute("""
                SELECT started_at, submitted_at FROM attempts WHERE student = ?
            """, (actor,)).fetchone()
            started = datetime.fromisoformat(row["started_at"])
            end = deadline(started)
            if row["submitted_at"] or not started <= now < end:
                raise HTTPException(409, "已交卷或个人时间已到")
            return {"deadline": end, "paper": PAPER}

    @app.post("/submit")
    def submit(actor: Student, answers: Answers):
        payload = answers.model_dump_json()
        with exam.connect(write=True) as db:
            row = db.execute("""
                SELECT started_at, submitted_at, answers FROM attempts WHERE student = ?
            """, (actor,)).fetchone()
            if not row:
                raise HTTPException(409, "请先开考")
            # 先辨认已持久化的交卷，再检查新写入的期限。断网重试可能已经跨过截止线。
            if row["submitted_at"]:
                if row["answers"] != payload:
                    raise HTTPException(409, "已交卷，不能换答案")
                return {"submitted_at": row["submitted_at"]}
            now = exam.now()
            started = datetime.fromisoformat(row["started_at"])
            if not started <= now < deadline(started) or published(db):
                raise HTTPException(409, "不在个人作答时间内")
            db.execute("""
                UPDATE attempts SET answers = ?, automatic = ?, submitted_at = ? WHERE student = ?
            """, (payload, answers.automatic(), now.isoformat(), actor))
            return {"submitted_at": now.isoformat()}

    @app.post("/grade/{student}")
    def grade(student: str, actor: Teacher, mark: Mark):
        with exam.connect(write=True) as db:
            require_grading(db, exam.now())
            saved = db.execute("""
                UPDATE attempts SET points = ?, feedback = ?, teacher = ?
                WHERE student = ? AND submitted_at IS NOT NULL AND points IS NULL
            """, (mark.points, mark.feedback, actor, student))
            if not saved.rowcount:
                raise HTTPException(409, "答卷不在待批队列")
            return {"student": student, "teacher": actor, "points": mark.points}

    @app.post("/publish")
    def publish(actor: Admin):
        with exam.connect(write=True) as db:
            now = exam.now()
            require_grading(db, now)
            submitted, marked = db.execute("""
                SELECT COUNT(*), COUNT(points) FROM attempts WHERE submitted_at IS NOT NULL
            """).fetchone()
            if not submitted or marked != submitted:
                raise HTTPException(409, "没有交卷或仍有待批题")
            db.execute("INSERT INTO publication VALUES (1, ?)", (now.isoformat(),))
            return {"results_published": True}

    return app
