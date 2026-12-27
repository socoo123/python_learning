import json

import httpx
import pytest

from labs.agent import suggest
from labs.model import openai_decider


@pytest.mark.parametrize("question", ["查物流", "我的订单到哪了？", "发货了吗？"])
def test_shipping_requires_lookup(question: str) -> None:
    result = suggest("alice", "A100", question)
    assert result.status == "answered"
    assert "A100" in result.answer and "已发货" in result.answer
    assert result.steps == ["lookup_order", "answer"]


@pytest.mark.parametrize("question", ["退款", "已发货能退款吗？", "怎么开发票？"])
def test_out_of_scope_skips_lookup(question: str) -> None:
    result = suggest("alice", "A100", question)
    assert result.status == "handoff"
    assert result.steps == ["handoff"]


def test_foreign_order_is_indistinguishable_from_missing() -> None:
    foreign = suggest("alice", "B200", "查物流")
    assert foreign == suggest("alice", "C300", "查物流")
    assert foreign.status == "handoff"
    assert foreign.steps == ["lookup_order", "handoff"]
    assert "待发货" not in foreign.answer
    assert "待发货" in suggest("bob", "B200", "查物流").answer


@pytest.mark.parametrize(
    "raw",
    [
        "不是 JSON",
        '{"action":"refund"}',
        '{"action":"lookup_order","user":"bob","order_id":"B200"}',
        '{"action":"answer"}',  # 动作合法，但还没有证据
    ],
)
def test_untrusted_action_cannot_skip_boundaries(raw: str) -> None:
    result = suggest("alice", "A100", "查物流", decide=lambda *_: raw)
    assert result.status == "handoff"
    assert result.steps == ["handoff"]
    assert "B200" not in result.answer


def test_model_cannot_write_customer_facing_text_even_after_lookup() -> None:
    def forge(question: str, status: str | None) -> str:
        if status is None:
            return '{"action":"lookup_order"}'
        return '{"action":"answer","answer":"已退款"}'

    result = suggest("alice", "A100", "查物流", decide=forge)
    assert result.status == "handoff"
    assert result.steps == ["lookup_order", "handoff"]
    assert "已退款" not in result.answer


def test_decision_budget_stops_a_loop_and_never_auto_answers() -> None:
    loop = suggest("alice", "A100", "查物流", decide=lambda *_: '{"action":"lookup_order"}')
    assert loop.status == "handoff"
    assert loop.steps == ["lookup_order"] * 3 + ["handoff"]
    limited = suggest("alice", "A100", "查物流", max_steps=1)
    assert limited.status == "handoff"
    assert limited.steps == ["lookup_order", "handoff"]


def _completion(content: str, finish: str = "stop", refusal: str | None = None) -> httpx.Response:
    message = {"content": content, "refusal": refusal}
    return httpx.Response(200, json={"choices": [{"finish_reason": finish, "message": message}]})


def test_openai_receives_only_question_and_observation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    observations = []
    actions = iter(['{"action":"lookup_order"}', '{"action":"answer"}'])

    def handle(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == "https://api.openai.com/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer test-only"
        assert request.extensions["timeout"]["read"] > 0
        body = json.loads(request.content)
        assert body["model"] == "test-model"
        output = body["response_format"]
        assert output["type"] == "json_schema"
        assert output["json_schema"]["strict"] is True
        schema = output["json_schema"]["schema"]
        assert schema["additionalProperties"] is False
        assert set(schema["properties"]["action"]["enum"]) == {"lookup_order", "answer", "handoff"}
        observations.append(json.loads(body["messages"][-1]["content"]))
        return _completion(next(actions))

    with httpx.Client(transport=httpx.MockTransport(handle), timeout=None) as client:
        decide = openai_decider(client, model="test-model")
        result = suggest("alice", "A100", "查物流", decide=decide)
    assert observations == [
        {"question": "查物流", "order_status": None},
        {"question": "查物流", "order_status": "已发货"},
    ]
    assert result.status == "answered"
    assert "已发货" in result.answer


@pytest.mark.parametrize(
    "failure",
    [
        httpx.ReadTimeout("私密信息"),
        httpx.Response(429),
        httpx.Response(200, json={"choices": []}),
        _completion('{"action":"lookup_order"}', finish="length"),
        _completion('{"action":"lookup_order"}', refusal="私密信息"),
        _completion("私密信息"),
    ],
)
def test_openai_faults_are_safe(
    monkeypatch: pytest.MonkeyPatch, failure: httpx.Response | httpx.HTTPError
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")

    def handle(request: httpx.Request) -> httpx.Response:
        if isinstance(failure, httpx.HTTPError):
            raise failure
        return failure

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        result = suggest("alice", "A100", "查物流", decide=openai_decider(client))
    assert result.status == "handoff"
    assert result.steps == ["handoff"]
    assert "私密信息" not in result.answer


def test_missing_key_never_sends_a_request(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def unexpected(request: httpx.Request) -> httpx.Response:
        pytest.fail("没有密钥时不应发出请求")

    with httpx.Client(transport=httpx.MockTransport(unexpected)) as client:
        result = suggest("alice", "A100", "查物流", decide=openai_decider(client))
    assert result.status == "handoff"
