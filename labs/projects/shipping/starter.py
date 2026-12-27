"""最初版本：单进程按到达顺序接收快照，适合演示正常路径。"""

from pathlib import Path

from fastapi import FastAPI

from labs.projects.shipping.contract import DATABASE, Event, Receipt, build_app


def create_app(db_path: Path = DATABASE) -> FastAPI:
    orders: dict[str, dict[str, str]] = {}

    def receive(event: Event) -> Receipt:
        orders.setdefault(event.order_id, {})[event.package_id] = event.status
        return "accepted"

    def snapshots(order_id: str) -> dict[str, str]:
        return orders.get(order_id, {})

    return build_app(db_path, receive, snapshots)
