from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient


FIRST = dict(event_id="ev-1", order_id="A100", package_id="P1", seq=4, status="delivered")
SECOND = dict(event_id="ev-2", order_id="A100", package_id="P2", seq=1, status="shipped")


def push(client, event):
    return client.post("/carrier/events", headers={"X-Carrier": "demo"}, json=event)


def answer(client, user="alice"):
    headers = {"X-User": user, "Idempotency-Key": "repeat"}
    ticket = client.post("/tickets", headers=headers, json={"order_id": "A100", "question": "查物流"})
    ticket.raise_for_status()
    path = f"/tickets/{ticket.json()['id']}/suggest"
    return client.post(path, headers=headers).raise_for_status().json()


def assert_summary(result, delivered, shipped, packed):
    assert result["status"] == "answered"
    for label, count in (("已签收", delivered), ("运输中", shipped), ("待发货", packed)):
        assert f"{label} {count} 件" in result["answer"]


@pytest.fixture
def client(target, tmp_path):
    with TestClient(target.create_app(tmp_path / "orders.db")) as client:
        yield client


def test_incomplete_evidence_then_two_packages(client):
    assert answer(client)["status"] == "handoff"
    assert push(client, FIRST).json() == {"result": "accepted"}
    assert answer(client)["status"] == "handoff"
    assert push(client, SECOND).json() == {"result": "accepted"}
    assert_summary(answer(client), 1, 1, 0)


def test_order_visibility_does_not_follow_ticket_ownership(client):
    push(client, FIRST)
    push(client, SECOND)
    denied = answer(client, "bob")
    assert denied["status"] == "handoff"
    assert "已签收" not in denied["answer"]


def test_reject_untrusted_and_invalid_pushes(client):
    assert client.post("/carrier/events", json=FIRST).status_code == 401
    assert push(client, FIRST | {"package_id": "P3"}).status_code == 404
    assert push(client, FIRST | {"seq": 0}).status_code == 422
    assert push(client, FIRST | {"status": "lost"}).status_code == 422
    push(client, SECOND)
    assert answer(client)["status"] == "handoff"


def test_replay_after_update_is_still_duplicate(client):
    push(client, FIRST)
    push(client, SECOND)
    push(client, SECOND | {"event_id": "ev-3", "seq": 2, "status": "delivered"})
    assert push(client, SECOND).json()["result"] == "duplicate"
    assert_summary(answer(client), 2, 0, 0)


def test_late_snapshot_is_recorded_once_without_regression(client):
    push(client, SECOND)
    push(client, FIRST)
    late = FIRST | {"event_id": "ev-late", "seq": 2, "status": "packed"}
    assert push(client, late).json()["result"] == "stale"
    assert push(client, late).json()["result"] == "duplicate"
    assert_summary(answer(client), 1, 1, 0)


@pytest.mark.parametrize("collision", [
    FIRST | {"status": "packed"},
    FIRST | {"event_id": "another"},
    FIRST | {"package_id": "P2", "seq": 7},
])
def test_conflicts_do_not_overwrite(client, collision):
    push(client, FIRST)
    push(client, SECOND)
    assert push(client, collision).status_code == 409
    assert_summary(answer(client), 1, 1, 0)


def test_newer_correction_has_precedence_over_status_rank(client):
    push(client, FIRST)
    push(client, SECOND)
    correction = FIRST | {"event_id": "ev-fix", "status": "packed", "seq": 12}
    assert push(client, correction).json()["result"] == "accepted"
    assert_summary(answer(client), 0, 1, 1)


def test_parallel_delivery_across_clients_and_restart(target, tmp_path):
    path = tmp_path / "shipping.db"
    with TestClient(target.create_app(path)) as a, TestClient(target.create_app(path)) as b:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda c: push(c, FIRST).json()["result"], (a, b)))
        assert sorted(results) == ["accepted", "duplicate"]
        push(b, SECOND)
        assert_summary(answer(a), 1, 1, 0)
    with TestClient(target.create_app(path)) as restarted:
        assert push(restarted, FIRST).json()["result"] == "duplicate"
        assert_summary(answer(restarted), 1, 1, 0)
