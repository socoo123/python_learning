from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from labs.api import create_app


PAYLOAD = {"order_id": "A100", "question": "我的订单到哪了？"}
ALICE = {"X-User": "alice", "Idempotency-Key": "req-1"}
BOB = {"X-User": "bob", "Idempotency-Key": "req-1"}


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(tmp_path / "tickets.sqlite3")) as client:
        yield client


@pytest.mark.parametrize(
    "invalid",
    [
        {"order_id": "  "},
        {"order_id": "A" * 65},
        {"question": "\n\t"},
        {"question": "问" * 501},
        {"owner": "bob"},
    ],
)
def test_payload_validation(client: TestClient, invalid: dict[str, str]) -> None:
    response = client.post("/tickets", headers=ALICE, json=PAYLOAD | invalid)
    assert response.status_code == 422


@pytest.mark.parametrize("identity", [{}, {"X-User": "mallory"}])
def test_auth(client: TestClient, identity: dict[str, str]) -> None:
    headers = {"Idempotency-Key": "req-1"} | identity
    assert client.post("/tickets", headers=headers, json=PAYLOAD).status_code == 401
    assert client.get("/tickets/1", headers=headers).status_code == 401
    assert client.post("/tickets/1/suggest", headers=headers).status_code == 401


@pytest.mark.parametrize("key", [None, "  ", "k" * 129])
def test_idempotency_key(client: TestClient, key: str | None) -> None:
    headers = {"X-User": "alice"}
    if key is not None:
        headers["Idempotency-Key"] = key
    assert client.post("/tickets", headers=headers, json=PAYLOAD).status_code == 422


def test_retry(client: TestClient) -> None:
    padded = {"order_id": " A100 ", "question": " 我的订单到哪了？\n"}
    first = client.post("/tickets", headers=ALICE, json=padded)
    assert first.status_code == 201
    ticket = first.json()
    assert isinstance(ticket["id"], int)
    assert ticket == {"id": ticket["id"], **PAYLOAD}

    retry = client.post("/tickets", headers=ALICE, json=PAYLOAD)
    assert retry.status_code == 200
    assert retry.json() == ticket
    for change in ({"order_id": "B200"}, {"question": "我想退货"}):
        conflict = client.post("/tickets", headers=ALICE, json=PAYLOAD | change)
        assert conflict.status_code == 409
    assert client.get(f"/tickets/{ticket['id']}", headers=ALICE).json() == ticket


def test_concurrent_retry(client: TestClient) -> None:
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(client.post, "/tickets", headers=ALICE, json=PAYLOAD)
        second = pool.submit(client.post, "/tickets", headers=ALICE, json=PAYLOAD)
        a, b = first.result(), second.result()
    assert sorted([a.status_code, b.status_code]) == [200, 201]
    assert a.json() == b.json()


def test_persistence(tmp_path: Path) -> None:
    path = tmp_path / "tickets.sqlite3"
    app = create_app(path)
    assert not path.exists()
    with TestClient(app) as original:
        ticket = original.post("/tickets", headers=ALICE, json=PAYLOAD).json()
    with TestClient(create_app(path)) as restarted:
        assert restarted.get(f"/tickets/{ticket['id']}", headers=ALICE).json() == ticket
        retry = restarted.post("/tickets", headers=ALICE, json=PAYLOAD)
        assert retry.status_code == 200
        assert retry.json() == ticket


def test_user_isolation(client: TestClient) -> None:
    ticket = client.post("/tickets", headers=ALICE, json=PAYLOAD).json()
    other = client.post("/tickets", headers=BOB, json=PAYLOAD | {"order_id": "B200"})
    assert other.status_code == 201
    assert other.json()["id"] != ticket["id"]

    for method, suffix in (("GET", ""), ("POST", "/suggest")):
        denied = client.request(method, f"/tickets/{ticket['id']}{suffix}", headers=BOB)
        missing = client.request(method, f"/tickets/999{suffix}", headers=BOB)
        assert denied.status_code == missing.status_code == 404
        assert denied.json() == missing.json()


def test_suggest(client: TestClient) -> None:
    ticket = client.post("/tickets", headers=ALICE, json=PAYLOAD).json()
    response = client.post(f"/tickets/{ticket['id']}/suggest", headers={"X-User": "alice"})
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "answered"
    assert "已发货" in result["answer"]
    assert PAYLOAD["question"] not in str(result["steps"])


def test_foreign_order_handoff(client: TestClient) -> None:
    # 工单属于 Alice，不代表工单里提到的订单也属于她。
    ticket = client.post("/tickets", headers=ALICE, json=PAYLOAD | {"order_id": "B200"}).json()
    response = client.post(f"/tickets/{ticket['id']}/suggest", headers=ALICE)
    assert response.status_code == 200
    assert response.json()["status"] == "handoff"
    assert "B200" not in response.text
