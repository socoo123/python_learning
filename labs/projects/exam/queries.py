"""两个版本共用的只读 HTTP 契约。写入方必须维护这里依赖的不变量。"""

import json

from fastapi import FastAPI, HTTPException

from labs.projects.exam.scenario import CLOSE, OPEN, Exam, Student, Teacher, published, require_grading


def read_api(exam: Exam) -> FastAPI:
    app = FastAPI(title="历史考试 · 本地演示")

    @app.get("/exam")
    def status():
        now = exam.now()
        phase = "scheduled" if now < OPEN else "open" if now < CLOSE else "closed"
        with exam.connect() as db:
            return {
                "phase": phase,
                "opens_at": OPEN,
                "closes_at": CLOSE,
                "results_published": published(db),
            }

    @app.get("/pending")
    def pending(actor: Teacher):
        with exam.connect() as db:
            require_grading(db, exam.now())
            rows = db.execute("""
                SELECT student, answers FROM attempts
                WHERE submitted_at IS NOT NULL AND points IS NULL ORDER BY student
            """)
            return [
                {"student": row["student"], "essay": json.loads(row["answers"])["essay"]}
                for row in rows
            ]

    @app.get("/results/{student}")
    def result(student: str, actor: Student):
        if student != actor:
            raise HTTPException(403, "只能查自己的成绩")
        with exam.connect() as db:
            if not published(db):
                raise HTTPException(409, "全场成绩尚未发布")
            row = db.execute("""
                SELECT student, automatic, points, automatic + points AS total, teacher, feedback
                FROM attempts WHERE student = ? AND submitted_at IS NOT NULL
            """, (actor,)).fetchone()
            if not row:
                raise HTTPException(404, "没有交卷记录")
            return dict(row)

    return app
