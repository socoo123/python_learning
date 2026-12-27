"""第一版值班台：固定调查步骤、单进程交接、持久化工单。"""

from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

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
    errors,
    offline_decide,
    release,
)


def investigate(incident: Incident, user: str, decide: Decide, max_steps: int) -> Run:
    # 值班脚本固定查五分钟指标和最近发布，只让模型拟工单。
    if max_steps <= 0:
        return report(incident, user, (), "step_limit")
    evidence = (errors(incident, 5), release(incident))
    try:
        raw = decide(incident, evidence)
    except DecisionError:
        return report(incident, user, evidence, "decision_error")
    try:
        draft = Draft.model_validate_json(raw)
    except ValidationError:
        return report(incident, user, evidence, "invalid_action")
    return report(incident, user, evidence, draft)


def create_app(
    db_path: Path = Path("labs/work/approval.sqlite3"),
    *,
    decide: Decide = offline_decide,
    max_steps: int = 4,
) -> FastAPI:
    app = create_desk(db_path)
    runs: dict[str, Run] = {}
    lock = Lock()

    def lookup(run_id: str, user: str) -> Run:
        run = runs.get(run_id)
        if run is None or (user != run.requester and user not in REVIEWERS):
            raise HTTPException(404, "unknown_run")
        return run

    @app.post("/runs", status_code=201)
    def start(body: Start, user: Requester) -> Run:
        run = investigate(body.incident(), user, decide, max_steps)
        with lock:
            runs[run.id] = run
        return run

    @app.get("/runs/{run_id}")
    def get_run(run_id: str, user: User) -> Run:
        with lock:
            return lookup(run_id, user)

    @app.post("/runs/{run_id}/review")
    def review(run_id: str, body: Review, user: Reviewer) -> Run:
        with lock:
            run = lookup(run_id, user)
            if run.status != "pending" or run.proposal != body.proposal:
                raise HTTPException(409, "proposal_conflict")
            ticket_id = None
            if body.decision == "approve":
                with transaction(db_path) as db:
                    ticket_id = write_ticket(db, run, user)
            result = run.model_copy(update={
                "status": "created" if ticket_id is not None else "rejected",
                "reviewer": user,
                "ticket_id": ticket_id,
            })
            runs[run_id] = result
            return result

    return app
