"""事故调查和审批分开执行。审批只重读快照，不再询问模型。"""

import sqlite3
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException
from pydantic import Field, TypeAdapter, ValidationError

from labs.projects.approval.desk import (
    REVIEWERS,
    Draft,
    Requester,
    Review,
    Reviewer,
    Run,
    Start,
    User,
    create_desk,
    report,
    transaction,
    write_ticket,
)
from labs.projects.approval.tools import (
    Decide,
    DecisionError,
    Incident,
    Observation,
    StrictModel,
    errors,
    offline_decide,
    release,
)


class ReadErrors(StrictModel):
    tool: Literal["errors"]
    minutes: int = Field(ge=1, le=5)


class ReadRelease(StrictModel):
    tool: Literal["release"]


# 写工单不属于模型动作空间。按 tool 选定一种参数结构，不接受额外字段。
action_parser = TypeAdapter(Annotated[ReadErrors | ReadRelease | Draft, Field(discriminator="tool")])


def investigate(incident: Incident, user: str, decide: Decide, max_steps: int) -> Run:
    evidence: tuple[Observation, ...] = ()
    for _ in range(max_steps):
        try:
            raw = decide(incident, evidence)
        except DecisionError:
            return report(incident, user, evidence, "decision_error")
        try:
            action = action_parser.validate_json(raw)
        except ValidationError:
            return report(incident, user, evidence, "invalid_action")

        if isinstance(action, ReadErrors):
            evidence += (errors(incident, action.minutes),)
        elif isinstance(action, ReadRelease):
            evidence += (release(incident),)
        elif {item.tool for item in evidence} == {"errors", "release"}:
            return report(incident, user, evidence, action)
        else:
            return report(incident, user, evidence, "missing_evidence")
    return report(incident, user, evidence, "step_limit")


def load(db: sqlite3.Connection, run_id: str, user: str) -> Run:
    row = db.execute("SELECT snapshot FROM runs WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "unknown_run")
    run = Run.model_validate_json(row["snapshot"])
    if user != run.requester and user not in REVIEWERS:
        raise HTTPException(404, "unknown_run")
    return run


def create_app(
    db_path: Path = Path("labs/work/approval.sqlite3"),
    *,
    decide: Decide = offline_decide,
    max_steps: int = 4,
) -> FastAPI:
    app = create_desk(db_path)
    with transaction(db_path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, snapshot TEXT NOT NULL)")

    @app.post("/runs", status_code=201)
    def start(body: Start, user: Requester) -> Run:
        # 策略耗时不占写锁。返回 201 时，即使调查失败也有快照可查。
        run = investigate(body.incident(), user, decide, max_steps)
        with transaction(db_path) as db:
            db.execute("INSERT INTO runs VALUES (?, ?)", (run.id, run.model_dump_json()))
        return run

    @app.get("/runs/{run_id}")
    def get_run(run_id: str, user: User) -> Run:
        with transaction(db_path) as db:
            return load(db, run_id, user)

    @app.post("/runs/{run_id}/review")
    def review(run_id: str, body: Review, user: Reviewer) -> Run:
        with transaction(db_path) as db:
            # 先取得数据库写权，再读旧状态；另一个进程等待后会看到最终结果。
            db.execute("BEGIN IMMEDIATE")
            run = load(db, run_id, user)
            if run.proposal != body.proposal:
                raise HTTPException(409, "proposal_conflict")
            status = "created" if body.decision == "approve" else "rejected"
            if run.status != "pending":
                if run.status == status and run.reviewer == user:
                    return run
                raise HTTPException(409, "already_reviewed")

            ticket_id = write_ticket(db, run, user) if status == "created" else None
            result = run.model_copy(update={
                "status": status, "reviewer": user, "ticket_id": ticket_id,
            })
            db.execute("UPDATE runs SET snapshot = ? WHERE id = ?", (result.model_dump_json(), run_id))
            return result

    return app
