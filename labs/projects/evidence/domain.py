"""共享的文档、证据和 HTTP 边界；检索与作答由工作区实现。"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Annotated, Literal, Protocol

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter


class Policy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    tenant: str = Field(pattern=r"^[a-z0-9_-]+$")
    code: str = Field(pattern=r"^[A-Z0-9_-]+$")
    version: int = Field(ge=1)
    effective: date
    expires: date | None = None
    title: str
    text: str


SNAPSHOT = date(2025, 6, 30)
POLICIES = TypeAdapter(tuple[Policy, ...]).validate_json(
    Path(__file__).with_name("policies.json").read_bytes()
)


@dataclass(frozen=True, slots=True)
class Citation:
    source_id: str
    tenant: str
    code: str
    version: int
    title: str
    start: int
    end: int
    quote: str


def cite(doc: Policy, start: int, end: int) -> Citation:
    """偏移量是原始 Python 字符串的半开区间，不是 UTF-8 字节数。"""
    key = f"{doc.tenant}/{doc.code}@{doc.version}:{start}-{end}"
    return Citation(key, doc.tenant, doc.code, doc.version, doc.title, start, end, doc.text[start:end])


@dataclass(frozen=True, slots=True)
class Hit:
    citation: Citation
    score: float
    matched: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Answer:
    status: Literal["answered", "refused"] = "refused"
    answer: str | None = None
    citation: Citation | None = None


class SelectionError(Exception):
    """选择服务不可用或响应不符合协议。"""


Selector = Callable[[str, tuple[Hit, ...]], str | None]


def first(question: str, hits: tuple[Hit, ...]) -> str:
    """离线基线只选第一条。调用者保证 hits 非空。"""
    return hits[0].citation.source_id


class Service(Protocol):
    def search(self, tenant: str, question: str) -> tuple[Hit, ...]: ...
    def ask(self, tenant: str, question: str) -> Answer: ...


class Query(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=2, max_length=200)


def current_tenant(x_user: Annotated[str, Header()] = "") -> str:
    # 仅模拟本地登录。生产环境应从已认证主体得到租户。
    tenant = {"alice": "north", "bob": "south"}.get(x_user)
    if tenant is None:
        raise HTTPException(401, "请提供有效的 X-User")
    return tenant


Tenant = Annotated[str, Depends(current_tenant)]


def http_app(service: Service) -> FastAPI:
    app = FastAPI(title="制度问答")

    @app.post("/search")
    def search(query: Query, tenant: Tenant) -> tuple[Hit, ...]:
        return service.search(tenant, query.question)

    @app.post("/ask")
    def ask(query: Query, tenant: Tenant) -> Answer:
        return service.ask(tenant, query.question)

    return app
