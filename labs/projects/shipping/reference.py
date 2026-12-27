"""以事件账本为唯一事实来源，按包裹版本取最新快照。"""

import sqlite3
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI, HTTPException

from labs.projects.shipping.contract import DATABASE, Event, Receipt, build_app


def create_app(db_path: Path = DATABASE) -> FastAPI:
    with closing(sqlite3.connect(db_path)) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS carrier_events (
                event_id TEXT PRIMARY KEY, order_id TEXT NOT NULL, package_id TEXT NOT NULL,
                seq INTEGER NOT NULL, status TEXT NOT NULL,
                UNIQUE(order_id, package_id, seq)
            )
        """)
        db.commit()

    def receive(event: Event) -> Receipt:
        record = (event.event_id, event.order_id, event.package_id, event.seq, event.status)
        with closing(sqlite3.connect(db_path)) as db, db:
            # 第一步就是写，由两个唯一约束裁决并发。迟到的快照也保留，便于追查和去重。
            inserted = db.execute(
                "INSERT INTO carrier_events VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                record,
            )
            if not inserted.rowcount:
                previous = db.execute(
                    "SELECT event_id, order_id, package_id, seq, status "
                    "FROM carrier_events WHERE event_id = ?", (event.event_id,)
                ).fetchone()
                if previous == record:
                    return "duplicate"
                raise HTTPException(409, "事件标识或包裹版本已被占用")
            newer = db.execute(
                "SELECT 1 FROM carrier_events WHERE order_id=? AND package_id=? AND seq>? LIMIT 1",
                (event.order_id, event.package_id, event.seq),
            ).fetchone()
            return "stale" if newer else "accepted"

    def snapshots(order_id: str) -> dict[str, str]:
        with closing(sqlite3.connect(db_path)) as db:
            return dict(db.execute("""
                SELECT package_id, status FROM (
                    SELECT package_id, status,
                           ROW_NUMBER() OVER (PARTITION BY package_id ORDER BY seq DESC) AS pos
                    FROM carrier_events WHERE order_id=?
                ) WHERE pos=1
            """, (order_id,)))

    return build_app(db_path, receive, snapshots)
