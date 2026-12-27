"""同一个客户端脚本：默认在进程内跑完整 API，--http 改走本机端口。"""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from fastapi.testclient import TestClient

from labs.api import create_app


def exercise(client: httpx.Client, order_id: str, question: str, key: str) -> None:
    headers = {"X-User": "alice", "Idempotency-Key": key}
    payload = {"order_id": order_id, "question": question}
    for _ in range(2):  # 模拟客户端没收到第一次响应，重发同一请求
        response = client.post("/tickets", headers=headers, json=payload)
        print("POST /tickets", response.status_code, response.json())
        response.raise_for_status()

    path = f"/tickets/{response.json()['id']}"
    ticket = client.get(path, headers={"X-User": "alice"}).raise_for_status()
    print("GET", path, ticket.status_code, ticket.json())
    reply = client.post(f"{path}/suggest", headers={"X-User": "alice"}).raise_for_status()
    print("POST", f"{path}/suggest", reply.status_code, reply.json())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--http", action="store_true", help="访问本机 8000 端口的实验服务")
    parser.add_argument("--order", default="A100")
    parser.add_argument("--question", default="我的订单到哪了？")
    parser.add_argument("--key", default="demo-1", help="不同请求使用不同的幂等键")
    args = parser.parse_args()
    if args.http:
        with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False) as client:
            exercise(client, args.order, args.question, args.key)
    else:
        with TemporaryDirectory() as directory:
            app = create_app(Path(directory) / "demo.sqlite3")
            with TestClient(app) as client:
                exercise(client, args.order, args.question, args.key)


if __name__ == "__main__":
    main()
