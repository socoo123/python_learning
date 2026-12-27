import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, closing, contextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Response
from fastapi import Path as PathParam
from pydantic import BaseModel, ConfigDict, Field

from labs.agent import Lookup, Suggestion, lookup_order, suggest


class TicketIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    order_id: str = Field(min_length=1, max_length=64)
    question: str = Field(min_length=1, max_length=500)


class Ticket(TicketIn):
    id: int


def current_user(x_user: Annotated[str, Header()] = "") -> str:
    # 仅在本地模拟登录，不能把客户端自报的身份用于生产鉴权。
    if x_user not in ("alice", "bob"):
        raise HTTPException(401, "请提供有效的 X-User")
    return x_user


User = Annotated[str, Depends(current_user)]
TicketId = Annotated[int, PathParam(ge=1, le=2**63 - 1)]
RequestKey = Annotated[str, Header(min_length=1, max_length=128, pattern=r"\S")]


def create_app(
    db_path: Path = Path(__file__).with_name("tickets.sqlite3"), *, lookup: Lookup = lookup_order
) -> FastAPI:
    @contextmanager
    def transaction() -> Iterator[sqlite3.Connection]:
        # 每次操作独占连接；with db 负责提交或回滚，closing 负责关闭。
        with closing(sqlite3.connect(db_path)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        with transaction() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS tickets (
                    id INTEGER PRIMARY KEY,
                    owner TEXT NOT NULL,
                    request_key TEXT NOT NULL,
                    order_id TEXT NOT NULL,
                    question TEXT NOT NULL,
                    UNIQUE (owner, request_key)
                )
            """)
        yield

    app = FastAPI(lifespan=lifespan)

    @app.post("/tickets", status_code=201)
    def create_ticket(
        ticket: TicketIn, user: User, idempotency_key: RequestKey, response: Response
    ) -> Ticket:
        key = (user, idempotency_key.strip())
        content = (ticket.order_id, ticket.question)
        with transaction() as db:
            # 先写，由唯一约束裁决并发请求，避免两个请求都查不到再同时插入。
            cursor = db.execute(
                """
                INSERT INTO tickets (owner, request_key, order_id, question)
                VALUES (?, ?, ?, ?) ON CONFLICT (owner, request_key) DO NOTHING
                """,
                key + content,
            )
            if cursor.rowcount == 1:
                return Ticket(
                    id=cursor.lastrowid, order_id=ticket.order_id, question=ticket.question
                )
            row = db.execute(
                "SELECT id, order_id, question FROM tickets WHERE owner = ? AND request_key = ?",
                key,
            ).fetchone()

        if (row["order_id"], row["question"]) != content:
            raise HTTPException(409, "同一幂等键不能用于不同的工单内容")
        response.status_code = 200
        return Ticket(**row)

    @app.get("/tickets/{ticket_id}")
    def get_ticket(ticket_id: TicketId, user: User) -> Ticket:
        with transaction() as db:
            row = db.execute(
                "SELECT id, order_id, question FROM tickets WHERE id = ? AND owner = ?",
                (ticket_id, user),
            ).fetchone()
        if row is None:
            raise HTTPException(404, "工单不存在")
        return Ticket(**row)

    @app.post("/tickets/{ticket_id}/suggest")
    def suggest_ticket(ticket_id: TicketId, user: User) -> Suggestion:
        ticket = get_ticket(ticket_id, user)
        return suggest(user, ticket.order_id, ticket.question, lookup=lookup)

    return app


app = create_app()
