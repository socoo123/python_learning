"""已提供的 HTTP 边界：承运商写快照，客服工具只能查询本人订单。"""

from collections.abc import Callable
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from labs.api import create_app as ticket_app

DATABASE = Path(__file__).with_name("shipping.sqlite3")
PACKAGES = {("alice", "A100"): ("P1", "P2"), ("bob", "B200"): ("P3",)}
ShipmentState = Literal["packed", "shipped", "delivered"]
Receipt = Literal["accepted", "duplicate", "stale"]


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    event_id: str = Field(min_length=1, max_length=64)
    order_id: str
    package_id: str
    seq: int = Field(ge=1, le=2**63 - 1)
    status: ShipmentState


def build_app(
    db_path: Path,
    receive: Callable[[Event], Receipt],
    snapshots: Callable[[str], dict[str, str]],
) -> FastAPI:
    def lookup(user: str, order_id: str) -> str | None:
        expected = PACKAGES.get((user, order_id))
        if expected is None:
            return None
        latest = snapshots(order_id)
        if not all(package in latest for package in expected):
            return None
        states = [latest[package] for package in expected]
        return (f"共 {len(states)} 件，已签收 {states.count('delivered')} 件，"
                f"运输中 {states.count('shipped')} 件，待发货 {states.count('packed')} 件")

    app = ticket_app(db_path, lookup=lookup)

    @app.post("/carrier/events")
    def push(event: Event, x_carrier: str = Header(default="")) -> dict[str, Receipt]:
        # 仅供本机演练，生产入口应验证上游身份和消息来源。
        if x_carrier != "demo":
            raise HTTPException(401, "缺少承运商身份")
        if not any(order == event.order_id and event.package_id in packages
                   for (_, order), packages in PACKAGES.items()):
            raise HTTPException(404, "未知包裹")
        return {"result": receive(event)}

    return app
