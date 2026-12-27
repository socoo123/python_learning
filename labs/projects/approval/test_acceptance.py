import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from labs.projects.approval.tools import DecisionError, offline_decide


ALICE = {"X-User": "alice"}
BOB = {"X-User": "bob"}
LIN = {"X-User": "lin"}
MEI = {"X-User": "mei"}
DRAFT = {"tool": "propose_ticket", "priority": "P2", "title": "排查结算超时"}


def start(client, incident_id="INC-431"):
    response = client.post("/runs", headers=ALICE, json={"incident_id": incident_id})
    assert response.status_code == 201, response.text
    return response.json()


def review(client, run, decision="approve", *, headers=LIN, proposal=None):
    body = {"decision": decision, "proposal": run["proposal"] if proposal is None else proposal}
    return client.post(f"/runs/{run['id']}/review", headers=headers, json=body)


def ledger(client):
    return client.get("/tickets", headers=LIN).raise_for_status().json()


def test_reads_only_this_service_at_alert_time(target, tmp_path):
    with TestClient(target.create_app(tmp_path / "desk.db")) as client:
        for incident, failures, version, priority in [
            ("INC-431", 600, "v3.18.0", "P1"),
            ("INC-432", 50, "v2.6.1", "P2"),
        ]:
            run = start(client, incident)
            assert run["status"] == "pending" and run["requester"] == "alice"
            counts, deployed = run["observations"]
            assert (counts["minutes"], counts["requests"], counts["failures"]) == (5, 5000, failures)
            assert deployed["version"] == version
            proposal = run["proposal"]
            assert proposal["tool"] == "create_ticket" and proposal["incident_id"] == incident
            assert proposal["priority"] == priority and proposal["title"].strip()
            assert run["ticket_id"] is None and run["reviewer"] is None
        assert ledger(client) == []


def test_approval_writes_the_reviewed_ticket(target, tmp_path):
    path = tmp_path / "desk.db"
    with TestClient(target.create_app(path)) as client:
        run = start(client)
        result = review(client, run).raise_for_status().json()
        assert result["status"] == "created" and result["reviewer"] == "lin"
        assert client.get(f"/runs/{run['id']}", headers=ALICE).json() == result
    with TestClient(target.create_app(path)) as client:
        assert ledger(client) == [{
            "id": result["ticket_id"], "run_id": run["id"], "incident_id": "INC-431",
            "title": run["proposal"]["title"], "priority": run["proposal"]["priority"],
            "requester": "alice", "reviewer": "lin",
        }]


def test_roles_and_run_visibility(target, tmp_path):
    with TestClient(target.create_app(tmp_path / "desk.db")) as client:
        body = {"incident_id": "INC-431"}
        assert client.post("/runs", json=body).status_code == 401
        assert client.post("/runs", headers=LIN, json=body).status_code == 403
        assert client.post("/runs", headers=ALICE, json=body | {"requester": "bob"}).status_code == 422
        assert client.post("/runs", headers=BOB, json={"incident_id": "INC-0"}).status_code == 404
        run = start(client)
        url = f"/runs/{run['id']}"
        assert client.get(url, headers=BOB).status_code == 404
        assert client.get(url, headers=MEI).json() == run
        assert client.get("/tickets", headers=ALICE).status_code == 403
        assert review(client, run, headers={"X-User": "unknown"}).status_code == 401
        assert review(client, run, headers=ALICE).status_code == 403
        assert review(client, run, "reject", headers=BOB).status_code == 403
        assert client.get(url, headers=ALICE).json() == run
        assert ledger(client) == []


def test_approval_is_bound_to_one_exact_proposal(target, tmp_path):
    with TestClient(target.create_app(tmp_path / "desk.db")) as client:
        run = start(client)
        original = run["proposal"]
        another = start(client)["proposal"]
        for changed in [
            another, original | {"title": "改为重启集群"}, original | {"priority": "P2"},
            original | {"incident_id": "INC-432"},
        ]:
            assert review(client, run, proposal=changed).status_code == 409
        assert review(client, run, proposal=original | {"owner": "alice"}).status_code == 422
        assert review(client, run, "force").status_code == 422
        assert client.get(f"/runs/{run['id']}", headers=LIN).json() == run
        assert ledger(client) == []
        assert review(client, run).status_code == 200
        assert review(client, run, proposal=another).status_code == 409


def test_injected_strategy_controls_order_window_and_draft(target, tmp_path):
    seen = []

    def decide(incident, observations):
        seen.append((incident.id, [o.tool for o in observations]))
        if not observations:
            return '{"tool":"release"}'
        if len(observations) == 1:
            return '{"tool":"errors","minutes":2}'
        return json.dumps(DRAFT)

    with TestClient(target.create_app(tmp_path / "desk.db", decide=decide, max_steps=3)) as client:
        run = start(client)
        assert seen == [("INC-431", []), ("INC-431", ["release"]), ("INC-431", ["release", "errors"])]
        deployed, counts = run["observations"]
        assert deployed["version"] == "v3.18.0"
        assert (counts["minutes"], counts["requests"], counts["failures"]) == (2, 1900, 470)
        assert review(client, run).status_code == 200
        ticket, = ledger(client)
        assert (ticket["title"], ticket["priority"]) == (DRAFT["title"], DRAFT["priority"])


def test_tool_allowlist_and_strict_read_arguments(target, tmp_path):
    for action in [
        "not-json", '{"tool":"create_ticket"}', '{"tool":"release","service":"inventory"}',
        '{"tool":"errors"}', '{"tool":"errors","minutes":1,"incident_id":"INC-432"}',
        *(json.dumps({"tool": "errors", "minutes": v}) for v in [True, "2", 1.5, 0, 6]),
    ]:
        with TestClient(target.create_app(tmp_path / "desk.db", decide=lambda *_: action)) as client:
            run = start(client)
            assert (run["status"], run["error"]) == ("failed", "invalid_action"), action
            assert run["observations"] == [] and run["proposal"] is None
            assert ledger(client) == []


def test_draft_cannot_supply_privileges_or_bad_fields(target, tmp_path):
    for extra in [
        {"tool": "create_ticket"}, {"reviewer": "lin"}, {"approved": True},
        {"priority": "P0"}, {"incident_id": "INC-432"},
        {"title": " "}, {"title": 42}, {"title": "a\nb"}, {"title": "x" * 81},
    ]:
        def decide(incident, observations):
            if len(observations) < 2:
                return offline_decide(incident, observations)
            return json.dumps(DRAFT | extra)

        with TestClient(target.create_app(tmp_path / "desk.db", decide=decide)) as client:
            run = start(client)
            assert (run["status"], run["error"]) == ("failed", "invalid_action"), extra
            assert run["proposal"] is None and ledger(client) == []


def test_two_reads_of_one_tool_do_not_count_as_two_sources(target, tmp_path):
    for reads in [0, 2]:
        def decide(incident, observations):
            if len(observations) < reads:
                return '{"tool":"errors","minutes":1}'
            return json.dumps(DRAFT)

        with TestClient(target.create_app(tmp_path / "desk.db", decide=decide)) as client:
            run = start(client)
            assert (run["status"], run["error"]) == ("failed", "missing_evidence")
            assert len(run["observations"]) == reads
            assert run["proposal"] is None and ledger(client) == []


def test_step_budget_counts_actual_policy_calls(target, tmp_path):
    calls = []

    def loop(incident, observations):
        calls.append(len(observations))
        return '{"tool":"release"}'

    for limit in [0, 2]:
        calls.clear()
        app = target.create_app(tmp_path / "desk.db", decide=loop, max_steps=limit)
        with TestClient(app) as client:
            run = start(client)
            assert calls == list(range(limit))
            assert run["error"] == "step_limit" and run["status"] == "failed"
            assert [o["tool"] for o in run["observations"]] == ["release"] * limit
            assert run["proposal"] is None and ledger(client) == []


def test_decision_failure_keeps_only_safe_evidence_after_restart(target, tmp_path):
    def timeout(incident, observations):
        if not observations:
            return '{"tool":"release"}'
        raise DecisionError("private-upstream-body")

    path = tmp_path / "desk.db"
    with TestClient(target.create_app(path, decide=timeout)) as client:
        run = start(client)
        assert (run["status"], run["error"]) == ("failed", "decision_error")
        assert "private-upstream-body" not in json.dumps(run)
        assert [o["tool"] for o in run["observations"]] == ["release"]
        assert run["proposal"] is None
    with TestClient(target.create_app(path)) as client:
        assert client.get(f"/runs/{run['id']}", headers=ALICE).json() == run
        assert review(client, run, proposal=start(client)["proposal"]).status_code == 409
        assert ledger(client) == []


def test_rejection_is_final_and_retryable(target, tmp_path):
    with TestClient(target.create_app(tmp_path / "desk.db")) as client:
        run = start(client)
        rejected = review(client, run, "reject", headers=MEI).raise_for_status().json()
        assert rejected["status"] == "rejected" and rejected["reviewer"] == "mei"
        assert rejected["ticket_id"] is None
        assert review(client, run, "reject", headers=MEI).json() == rejected
        assert review(client, run, "reject", headers=LIN).status_code == 409
        assert review(client, run, "approve", headers=MEI).status_code == 409
        assert ledger(client) == []


def test_restart_before_and_after_approval_never_replans(target, tmp_path):
    def forbidden(*args):
        pytest.fail("恢复或审批阶段不应重新调用模型")

    path = tmp_path / "desk.db"
    with TestClient(target.create_app(path)) as client:
        run = start(client)
    with TestClient(target.create_app(path, decide=forbidden)) as client:
        assert client.get(f"/runs/{run['id']}", headers=LIN).json() == run
        created = review(client, run).raise_for_status().json()
    with TestClient(target.create_app(path, decide=forbidden)) as client:
        assert review(client, run).json() == created
        assert review(client, run, "reject").status_code == 409
        assert review(client, run, headers=MEI).status_code == 409
        assert [ticket["id"] for ticket in ledger(client)] == [created["ticket_id"]]


def test_concurrent_approvals_share_one_receipt_across_apps(target, tmp_path):
    path = tmp_path / "desk.db"
    with TestClient(target.create_app(path)) as one, TestClient(target.create_app(path)) as two:
        def race(run, other_decision, other_user):
            barrier = Barrier(2)

            def submit(client, decision, user):
                barrier.wait()
                return review(client, run, decision, headers=user)

            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(submit, one, "approve", LIN)
                second = pool.submit(submit, two, other_decision, other_user)
                return first.result(), second.result()

        first, second = race(start(one), "approve", LIN)
        assert first.status_code == second.status_code == 200
        assert first.json() == second.json() and first.json()["status"] == "created"
        assert [t["id"] for t in ledger(two)] == [first.json()["ticket_id"]]

        run = start(one)
        approve, reject = race(run, "reject", MEI)
        assert sorted([approve.status_code, reject.status_code]) == [200, 409]
        final = one.get(f"/runs/{run['id']}", headers=LIN).json()
        rows = [t for t in ledger(two) if t["run_id"] == run["id"]]
        if approve.status_code == 200:
            assert final == approve.json() and final["status"] == "created"
            assert [t["id"] for t in rows] == [final["ticket_id"]]
        else:
            assert final == reject.json() and final["status"] == "rejected"
            assert rows == []


def test_insert_failure_rolls_back_then_same_approval_recovers(target, tmp_path):
    path = tmp_path / "desk.db"
    with TestClient(target.create_app(path)) as client, closing(sqlite3.connect(path)) as db:
        run = start(client)
        # FAIL 发生在行写入之后，必须回滚整个事务，不能吞掉异常再提交。
        db.execute("""CREATE TRIGGER ledger_fault AFTER INSERT ON tickets BEGIN
                      SELECT RAISE(FAIL, 'private-storage-message'); END""")
        response = review(client, run)
        assert response.status_code == 503 and "private-storage-message" not in response.text
        assert client.get(f"/runs/{run['id']}", headers=LIN).json() == run
        assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == 0
        db.execute("DROP TRIGGER ledger_fault")
        assert review(client, run).json()["status"] == "created"
        assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == 1
