"""只走 HTTP。每例独占数据库；同一例可让多个应用争用同一份数据。"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

OPEN = datetime(2026, 9, 1, 9, tzinfo=timezone(timedelta(hours=8)))
CLOSE = OPEN + timedelta(hours=1)
TICK = timedelta(microseconds=1)
ANSWERS = {"single": "B", "multi": ["C", "A"], "essay": "统一尺度减少了跨郡核算的误差。"}
MARK = {"points": 38, "feedback": "说明了机制，可再举例。"}


@dataclass
class Session:
    path: Path
    now: datetime = OPEN

    def client(self, target):
        return TestClient(target.create_app(db_path=self.path, clock=lambda: self.now))


@pytest.fixture
def exam(tmp_path):
    return Session(tmp_path / "history.sqlite3")


def post(client, actor, path, body=None):
    return client.post(path, headers={"X-Actor": actor}, json=body)


def get(client, actor, path):
    return client.get(path, headers={"X-Actor": actor})


def ok(response):
    assert response.status_code == 200, response.text
    return response.json()


def hand_in(client, student="s1", answers=ANSWERS):
    ok(post(client, student, "/start"))
    return ok(post(client, student, "/submit", answers))


def race(left, right):
    gate = Barrier(2)

    def send(action):
        gate.wait()
        return action()

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(send, (left, right)))


def test_roles_and_untrusted_student_fields(target, exam):
    c = exam.client(target)
    assert c.post("/start").status_code == 401
    assert post(c, "unknown", "/start").status_code == 401
    assert post(c, "t1", "/start").status_code == 403
    assert post(c, "admin", "/submit", ANSWERS).status_code == 403
    assert post(c, "s1", "/submit", ANSWERS).status_code == 409
    ok(post(c, "s1", "/start"))
    for patch in ({"student": "s2"}, {"automatic": 50}, {"multi": ["A", "A"]}, {"single": "D"}):
        assert post(c, "s1", "/submit", ANSWERS | patch).status_code == 422
    ok(post(c, "s1", "/submit", ANSWERS))
    exam.now = CLOSE
    assert get(c, "s1", "/pending").status_code == 403
    assert post(c, "admin", "/grade/s1", MARK).status_code == 403
    assert post(c, "t1", "/publish").status_code == 403
    assert get(c, "t2", "/results/s1").status_code == 403


def test_open_is_not_results_published(target, exam):
    c = exam.client(target)
    exam.now = OPEN - TICK
    assert ok(c.get("/exam"))["phase"] == "scheduled"
    assert post(c, "s1", "/start").status_code == 409
    exam.now = OPEN.astimezone(UTC)
    status = ok(c.get("/exam"))
    assert status["phase"] == "open" and status["results_published"] is False
    paper = ok(post(c, "s1", "/start"))["paper"]
    assert set(paper) == {"single", "multi", "essay"}
    assert set(ok(post(c, "s1", "/submit", ANSWERS))) == {"submitted_at"}
    exam.now = CLOSE - TICK
    assert get(c, "s1", "/results/s1").status_code == 409
    assert get(c, "t1", "/pending").status_code == 409
    assert post(c, "t1", "/grade/s1", MARK).status_code == 409
    assert post(c, "admin", "/publish").status_code == 409
    exam.now = CLOSE
    assert ok(get(c, "t1", "/pending")) == [{"student": "s1", "essay": ANSWERS["essay"]}]


def test_restart_cannot_extend_personal_deadline(target, exam):
    with exam.client(target) as first:
        start = ok(post(first, "s1", "/start"))
        ok(post(first, "s2", "/start"))
    end = OPEN + timedelta(minutes=30)
    exam.now = (end - TICK).astimezone(UTC)
    c = exam.client(target)
    resumed = ok(post(c, "s1", "/start"))
    assert datetime.fromisoformat(start["deadline"]) == end
    assert datetime.fromisoformat(resumed["deadline"]) == end
    ok(post(c, "s2", "/submit", ANSWERS))
    exam.now = end
    assert post(c, "s1", "/submit", ANSWERS).status_code == 409
    assert post(c, "s1", "/start").status_code == 409


def test_late_start_clipped_to_global_close(target, exam):
    c = exam.client(target)
    exam.now = CLOSE - timedelta(minutes=5)
    start = ok(post(c, "s1", "/start"))
    assert datetime.fromisoformat(start["deadline"]) == CLOSE
    exam.now = CLOSE
    assert post(c, "s1", "/submit", ANSWERS).status_code == 409
    assert post(c, "s2", "/start").status_code == 409
    assert post(c, "t1", "/grade/s1", MARK).status_code == 409
    assert post(c, "admin", "/publish").status_code == 409


def test_retry_after_close_preserves_receipt_and_answers(target, exam):
    c = exam.client(target)
    receipt = hand_in(c)
    assert datetime.fromisoformat(receipt["submitted_at"]) == OPEN
    assert post(c, "s1", "/submit", ANSWERS | {"essay": "修改答案"}).status_code == 409
    exam.now = CLOSE
    retry = post(exam.client(target), "s1", "/submit", ANSWERS | {"multi": ["A", "C"]})
    assert ok(retry) == receipt
    assert ok(get(c, "t2", "/pending")) == [{"student": "s1", "essay": ANSWERS["essay"]}]


def test_concurrent_identical_submissions_share_receipt(target, exam):
    left, right = exam.client(target), exam.client(target)
    ok(post(left, "s1", "/start"))
    a, b = race(
        lambda: post(left, "s1", "/submit", ANSWERS),
        lambda: post(right, "s1", "/submit", ANSWERS),
    )
    assert ok(a) == ok(b)
    exam.now = CLOSE
    assert ok(get(right, "t1", "/pending")) == [{"student": "s1", "essay": ANSWERS["essay"]}]


def test_concurrent_different_submissions_pick_one_whole_answer(target, exam):
    left, right = exam.client(target), exam.client(target)
    ok(post(left, "s1", "/start"))
    hand_in(right, "s2")
    other = ANSWERS | {"essay": "统一文字减少了公文歧义。", "single": "A"}
    a, b = race(
        lambda: post(left, "s1", "/submit", ANSWERS),
        lambda: post(right, "s1", "/submit", other),
    )
    assert sorted([a.status_code, b.status_code]) == [200, 409]
    winner, automatic = (ANSWERS, 50) if a.status_code == 200 else (other, 30)
    exam.now = CLOSE
    ok(post(left, "t1", "/grade/s2", MARK))
    assert ok(get(right, "t1", "/pending")) == [{"student": "s1", "essay": winner["essay"]}]
    ok(post(right, "t2", "/grade/s1", MARK))
    ok(post(right, "admin", "/publish"))
    assert ok(get(left, "s1", "/results/s1"))["automatic"] == automatic


def test_invalid_mark_does_not_take_the_lock(target, exam):
    c = exam.client(target)
    hand_in(c)
    exam.now = CLOSE
    for invalid in (-1, 51, True, 2.5, "3"):
        assert post(c, "t1", "/grade/s1", MARK | {"points": invalid}).status_code == 422
    assert post(c, "t1", "/grade/s1", MARK | {"feedback": " "}).status_code == 422
    ok(post(c, "t2", "/grade/s1", MARK | {"points": 0}))
    assert ok(get(c, "t1", "/pending")) == []
    assert post(c, "t2", "/grade/s1", MARK).status_code == 409


def test_two_teachers_race_and_only_winners_mark_survives(target, exam):
    left, right = exam.client(target), exam.client(target)
    hand_in(left)
    hand_in(right, "s2")
    exam.now = CLOSE
    second = {"points": 47, "feedback": "论证充分。"}
    a, b = race(
        lambda: post(left, "t1", "/grade/s1", MARK),
        lambda: post(right, "t2", "/grade/s1", second),
    )
    assert sorted([a.status_code, b.status_code]) == [200, 409]
    teacher, mark = ("t1", MARK) if a.status_code == 200 else ("t2", second)
    ok(post(left, "t1", "/grade/s2", MARK))
    ok(post(right, "admin", "/publish"))
    result = ok(get(left, "s1", "/results/s1"))
    assert result["teacher"] == teacher and result["points"] == mark["points"]
    assert result["feedback"] == mark["feedback"] and result["total"] == 50 + mark["points"]


def test_publication_is_all_or_nothing(target, exam):
    c = exam.client(target)
    hand_in(c)
    hand_in(c, "s2")
    exam.now = CLOSE
    ok(post(c, "t1", "/grade/s1", MARK))
    assert post(c, "admin", "/publish").status_code == 409
    assert ok(c.get("/exam"))["results_published"] is False
    assert get(c, "s1", "/results/s1").status_code == 409
    ok(post(c, "t2", "/grade/s2", MARK | {"points": 0}))
    assert get(c, "s2", "/results/s2").status_code == 409
    ok(post(c, "admin", "/publish"))
    status = ok(c.get("/exam"))
    assert status["phase"] == "closed" and status["results_published"] is True
    assert ok(get(c, "s2", "/results/s2"))["total"] == 50
    assert post(c, "t2", "/grade/s1", MARK).status_code == 409
    assert post(c, "admin", "/publish").status_code == 409


def test_missing_submission_does_not_block_release(target, exam):
    c = exam.client(target)
    hand_in(c)
    ok(post(c, "s2", "/start"))
    exam.now = CLOSE
    ok(post(c, "t1", "/grade/s1", MARK))
    ok(post(c, "admin", "/publish"))
    assert ok(get(c, "s1", "/results/s1"))["total"] == 88
    assert get(c, "s2", "/results/s2").status_code == 404
    assert get(c, "s2", "/results/s1").status_code == 403


def test_exact_choice_scoring_and_student_isolation(target, exam):
    c = exam.client(target)
    hand_in(c, "s1", ANSWERS | {"multi": ["A"]})
    hand_in(c, "s2", ANSWERS | {"single": "C", "multi": ["A", "B", "C"]})
    exam.now = CLOSE
    ok(post(c, "t1", "/grade/s1", MARK))
    ok(post(c, "t1", "/grade/s2", MARK | {"points": 50}))
    ok(post(c, "admin", "/publish"))
    assert get(c, "s1", "/results/s2").status_code == 403
    assert get(c, "s2", "/results/s1").status_code == 403
    s1 = ok(get(c, "s1", "/results/s1"))
    s2 = ok(get(c, "s2", "/results/s2"))
    assert (s1["automatic"], s1["total"]) == (20, 58)
    assert (s2["automatic"], s2["total"]) == (0, 50)


def test_restart_preserves_queue_marks_and_publication(target, exam):
    with exam.client(target) as c:
        hand_in(c)
        hand_in(c, "s2")
    exam.now = CLOSE
    with exam.client(target) as c:
        ok(post(c, "t1", "/grade/s1", MARK))
    with exam.client(target) as c:
        assert ok(get(c, "t2", "/pending")) == [{"student": "s2", "essay": ANSWERS["essay"]}]
        ok(post(c, "t2", "/grade/s2", MARK))
        ok(post(c, "admin", "/publish"))
    with exam.client(target) as c:
        assert ok(c.get("/exam"))["results_published"] is True
        assert ok(get(c, "s1", "/results/s1")) == {
            "student": "s1", "teacher": "t1", "automatic": 50, "total": 88, **MARK,
        }
