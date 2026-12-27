"""实验提供的边界：本机身份、交接单协议和真正的 SQLite 工单簿。"""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import Field

from labs.projects.approval.tools import INCIDENTS, Incident, Observation, StrictModel


class Start(StrictModel):
    incident_id: str

    def incident(self) -> Incident:
        if self.incident_id not in INCIDENTS:
            raise HTTPException(404, "unknown_incident")
        return INCIDENTS[self.incident_id]


class TicketFields(StrictModel):
    title: str = Field(min_length=1, max_length=80, pattern=r"^[^\r\n]*\S[^\r\n]*$")
    priority: Literal["P1", "P2"]


class Draft(TicketFields):
    tool: Literal["propose_ticket"]


class Proposal(TicketFields):
    id: str
    incident_id: str
    tool: Literal["create_ticket"]


class Review(StrictModel):
    decision: Literal["approve", "reject"]
    proposal: Proposal


Failure = Literal["invalid_action", "missing_evidence", "decision_error", "step_limit"]


class Run(StrictModel):
    id: str
    incident_id: str
    requester: str
    observations: tuple[Observation, ...]
    status: Literal["failed", "pending", "created", "rejected"]
    error: Failure | None = None
    proposal: Proposal | None = None
    reviewer: str | None = None
    ticket_id: int | None = None


def report(
    incident: Incident, user: str, observations: tuple[Observation, ...], result: Draft | Failure
) -> Run:
    proposal = None
    if isinstance(result, Draft):
        proposal = Proposal(
            id=uuid4().hex, incident_id=incident.id, tool="create_ticket",
            title=result.title, priority=result.priority,
        )
    return Run(
        id=uuid4().hex, incident_id=incident.id, requester=user, observations=observations,
        status="pending" if proposal else "failed", proposal=proposal,
        error=result if isinstance(result, str) else None,
    )


# X-User 模拟认证后的身份。只在本机使用，角色不可从模型或审批正文传入。
REQUESTERS = {"alice", "bob"}
REVIEWERS = {"lin", "mei"}


def current_user(x_user: Annotated[str, Header()] = "") -> str:
    if x_user not in REQUESTERS and x_user not in REVIEWERS:
        raise HTTPException(401, "unknown_user")
    return x_user


User = Annotated[str, Depends(current_user)]


def requester(user: User) -> str:
    if user not in REQUESTERS:
        raise HTTPException(403, "requester_required")
    return user


def reviewer(user: User) -> str:
    if user not in REVIEWERS:
        raise HTTPException(403, "reviewer_required")
    return user


Requester = Annotated[str, Depends(requester)]
Reviewer = Annotated[str, Depends(reviewer)]


@contextmanager
def transaction(path: Path) -> Iterator[sqlite3.Connection]:
    try:
        with closing(sqlite3.connect(path)) as db, db:
            db.row_factory = sqlite3.Row
            yield db
    except (sqlite3.OperationalError, sqlite3.IntegrityError) as exc:
        raise HTTPException(503, "ledger_unavailable") from exc


def create_desk(path: Path) -> FastAPI:
    app = FastAPI(title="事故值班台")
    path.parent.mkdir(parents=True, exist_ok=True)
    with transaction(path) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS tickets (
                id INTEGER PRIMARY KEY,
                run_id TEXT NOT NULL UNIQUE,
                incident_id TEXT NOT NULL,
                title TEXT NOT NULL,
                priority TEXT NOT NULL,
                requester TEXT NOT NULL,
                reviewer TEXT NOT NULL,
                CHECK (requester <> reviewer)
            )
        """)

    @app.get("/tickets")
    def tickets(user: Reviewer) -> list[dict]:
        with transaction(path) as db:
            return [dict(row) for row in db.execute("SELECT * FROM tickets ORDER BY id")]

    return app


def write_ticket(db: sqlite3.Connection, run: Run, user: str) -> int:
    """只读服务端已有提案。事务由调用方持有，与审批结果一起提交。"""
    proposal = run.proposal
    if run.status != "pending" or proposal is None:
        raise HTTPException(409, "not_pending")
    cursor = db.execute(
        """INSERT INTO tickets (run_id, incident_id, title, priority, requester, reviewer)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (run.id, run.incident_id, proposal.title, proposal.priority, run.requester, user),
    )
    return cursor.lastrowid
