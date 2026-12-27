"""旧教务流程：统一收卷铃、单次交卷、可改稿、全员到齐才放榜。"""

from pathlib import Path

from fastapi import FastAPI, HTTPException

from labs.projects.exam.queries import read_api
from labs.projects.exam.scenario import (
    CLOSE, OPEN, PAPER, STUDENTS, Admin, Answers, Clock, Exam, Mark, Student, Teacher,
    demo_clock, published, require_grading,
)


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
                SELECT submitted_at FROM attempts WHERE student = ?
            """, (actor,)).fetchone()
            if row["submitted_at"]:
                raise HTTPException(409, "已经交卷")
            return {"deadline": CLOSE, "paper": PAPER}

    @app.post("/submit")
    def submit(actor: Student, answers: Answers):
        with exam.connect(write=True) as db:
            now = exam.now()
            if not OPEN <= now < CLOSE or published(db):
                raise HTTPException(409, "考试不开放")
            saved = db.execute("""
                UPDATE attempts SET answers = ?, automatic = ?, submitted_at = ?
                WHERE student = ? AND submitted_at IS NULL
            """, (answers.model_dump_json(), answers.automatic(), now.isoformat(), actor))
            if not saved.rowcount:
                raise HTTPException(409, "请先开考，且只能交卷一次")
            return {"submitted_at": now.isoformat()}

    @app.post("/grade/{student}")
    def grade(student: str, actor: Teacher, mark: Mark):
        with exam.connect(write=True) as db:
            require_grading(db, exam.now())
            # 旧流程允许老师在发布前修订分数和批注。
            saved = db.execute("""
                UPDATE attempts SET points = ?, feedback = ?, teacher = ?
                WHERE student = ? AND submitted_at IS NOT NULL
            """, (mark.points, mark.feedback, actor, student))
            if not saved.rowcount:
                raise HTTPException(409, "没有已交答卷")
            return {"student": student, "teacher": actor, "points": mark.points}

    @app.post("/publish")
    def publish(actor: Admin):
        with exam.connect(write=True) as db:
            now = exam.now()
            require_grading(db, now)
            marked = db.execute("SELECT COUNT(points) FROM attempts").fetchone()[0]
            if marked != len(STUDENTS):
                raise HTTPException(409, "要求全员交卷并批完")
            db.execute("INSERT INTO publication VALUES (1, ?)", (now.isoformat(),))
            return {"results_published": True}

    return app
