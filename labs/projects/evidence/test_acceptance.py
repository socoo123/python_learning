"""HTTP、隔离、原文、选择器及离线发布线。target 来自 workshop。"""

import json
from datetime import date

import httpx
import pytest
from fastapi.testclient import TestClient

from labs.projects.evidence.domain import Answer, Policy, SelectionError
from labs.projects.evidence.evaluate import evaluate
from labs.projects.evidence.online import chat_selector


def policy(code: str, text: str, *, tenant: str = "north", version: int = 1) -> Policy:
    return Policy(
        tenant=tenant, code=code, text=text, title="行政部通知",
        version=version, effective=date(2024, 1, 1),
    )


def test_http_identity_and_input(target):
    with TestClient(target.create_app()) as client:
        for endpoint in ("/ask", "/search"):
            query = {"question": "加班调休有效期"}
            assert client.post(endpoint, json=query).status_code == 401
            client.headers["X-User"] = "alice"
            for bad in (dict(query, tenant="south"), {"question": "   "}, {"question": "问" * 201}):
                assert client.post(endpoint, json=bad).status_code == 422
            del client.headers["X-User"]


def test_exact_phrase_returns_original_evidence(target):
    with TestClient(target.create_app(), headers={"X-User": "alice"}) as client:
        query = {"question": "  加班调休有效期  "}
        result = client.post("/ask", json=query).json()
        assert result["status"] == "answered"
        citation = result["citation"]
        assert result["answer"] == citation["quote"] == "加班调休有效期为自加班之日起90个自然日。"
        assert citation["code"] == "LEAVE" and citation["version"] == 1
        candidates = client.post("/search", json=query).json()
        assert candidates[0]["citation"] == citation


def test_source_uses_original_character_span_not_normalized_text(target):
    quote = "ＶＰＮ账号审核周期为2天；外包人员须另附担保。"
    doc = policy("ACCESS", "适用上海分部。\r\n　" + quote + "停用后立即回收。")
    unrelated = policy("DESK", "访客须登记。")
    first = target.KnowledgeBase([doc, unrelated]).ask("north", "账号审核周期")
    assert first.answer == quote
    source = first.citation
    assert source.title == doc.title and doc.text[source.start:source.end] == quote
    assert source.source_id == f"north/ACCESS@1:{source.start}-{source.end}"
    reordered = target.KnowledgeBase([unrelated, doc]).ask("north", "vpn账号审核周期")
    assert reordered == first


def test_snapshot_replaces_older_versions_and_does_not_revive_them(target):
    old = policy("EDU", "培训补贴标准为100元。")
    current = policy("EDU", "培训补贴年度标准为300元。", version=2).model_copy(
        update={"effective": date(2025, 1, 1), "expires": date(2025, 7, 1)}
    )
    future = policy("EDU", "培训补贴标准为500元。", version=3).model_copy(
        update={"effective": date(2025, 9, 1)}
    )

    def query(day):
        kb = target.KnowledgeBase([future, current, old], as_of=day)
        return kb.ask("north", "培训补贴标准")

    assert query(date(2024, 12, 31)).answer == old.text
    assert query(date(2025, 1, 1)).answer == current.text
    assert query(date(2025, 7, 1)) == Answer()
    assert query(date(2025, 9, 1)).answer == future.text


def test_duplicate_source_identity_is_rejected(target):
    with pytest.raises(ValueError):
        target.KnowledgeBase([policy("EDU", "补贴100元。"), policy("EDU", "补贴500元。")])


def test_isolation_precedes_statistics_and_top_k(target):
    visible = policy("CAB", "夜班打车每月报销上限为500元。")
    blocked = [
        policy("CAB", "夜班打车报销上限为2000元。", tenant="south", version=5),
        policy("CAR", "夜班打车报销上限为900元。", tenant="south"),
    ]
    question = "夜班打车报销上限"
    local = target.KnowledgeBase([visible], k=1).search("north", question)
    assert local and local[0].citation.quote == visible.text
    mixed = target.KnowledgeBase([*blocked, visible], k=1)
    assert mixed.search("north", question) == local
    assert mixed.search("unknown", question) == ()


def test_scores_explain_matches_and_order_independent_of_ingestion(target):
    docs = [
        policy("B", "会议室预约需要登记。"),
        policy("A", "会议室预约需要登记。"),
        policy("Z", "会议室预约时限为7天。"),
    ]
    question = "会议室预约时限"
    hits = target.KnowledgeBase(docs, threshold=0.01, k=2).search("north", question)
    assert [h.citation.code for h in hits] == ["Z", "A"]
    assert 0 < hits[1].score < hits[0].score <= 1
    for hit in hits:
        assert hit.matched and all(t in question and t in hit.citation.quote for t in hit.matched)
    assert target.KnowledgeBase(docs[::-1], threshold=0.01, k=2).search("north", question) == hits
    strict = target.KnowledgeBase(docs, threshold=hits[0].score)
    assert strict.search("north", question) == hits[:1]


def test_identical_question_gets_tenant_specific_current_policy(target):
    with TestClient(target.create_app()) as client:
        for user, tenant, limit in (("alice", "north", "600元"), ("bob", "south", "520元")):
            result = client.post(
                "/ask", headers={"X-User": user}, json={"question": "北京出差住宿费上限多少？"}
            ).json()
            assert result["status"] == "answered"
            assert result["citation"]["tenant"] == tenant
            assert limit in result["answer"] == result["citation"]["quote"]


def test_missing_evidence_stops_before_selection(target):
    def unexpected(question, hits):
        pytest.fail(f"无证据时不应请求选择服务：{question}")

    kb = target.KnowledgeBase(select=unexpected)
    for question in ("展会布展补贴每天多少？", "客户数据删除流程", "餐厅营业时间"):
        assert kb.ask("north", question) == Answer()
    assert kb.ask("unknown", "申请年假") == Answer()


def test_selector_can_pick_non_first_candidate(target):
    docs = [policy("A", "采购审批由财务负责。"), policy("B", "采购审批由总经理负责。")]
    kb = target.KnowledgeBase(docs, select=lambda question, hits: hits[-1].citation.source_id)
    hits = kb.search("north", "采购审批")
    assert len(hits) == 2
    result = kb.ask("north", "采购审批")
    assert result == Answer("answered", hits[1].citation.quote, hits[1].citation)


def test_rejects_unoffered_sources_and_selection_failures(target):
    docs = [policy("A", "采购审批由总经理负责。"), policy("B", "采购审批由财务负责。")]
    question = "采购审批"
    offered = target.KnowledgeBase(docs).search("north", question)
    assert len(offered) == 2
    for invalid in (None, "虚构制度", offered[1].citation.source_id, offered[0].citation.source_id + "补贴"):
        kb = target.KnowledgeBase(docs, k=1, select=lambda q, hits: invalid)
        assert kb.ask("north", question) == Answer()

    def unavailable(question, hits):
        raise SelectionError("不应返回给用户的响应详情")

    assert target.KnowledgeBase(docs, select=unavailable).ask("north", question) == Answer()


def test_online_adapter_discloses_only_candidates_and_rejects_bad_output(target):
    doc = policy("A", "订餐截止时间为上午十点。")
    other = policy("A", "订餐截止时间为下午三点。", tenant="south")
    contents = iter(['{"index":0}', '{"index":-1}', '{"index":0,"answer":"伪造"}', 'not JSON'])

    def handle(request):
        payload = json.loads(request.content)
        data = json.loads(payload["messages"][-1]["content"])
        assert data == {"question": "订餐截止时间", "quotes": [doc.text]}
        choice = {"finish_reason": "stop", "message": {"content": next(contents)}}
        return httpx.Response(200, json={"choices": [choice]})

    with httpx.Client(base_url="https://example.invalid/v1/", transport=httpx.MockTransport(handle)) as client:
        kb = target.KnowledgeBase([doc, other], select=chat_selector(client, model="local"))
        assert kb.ask("north", "订餐截止时间").answer == doc.text
        for _ in range(3):
            assert kb.ask("north", "订餐截止时间") == Answer()


def test_offline_release_gate(target):
    report = evaluate(target.KnowledgeBase())
    assert report.passed, "\n".join(report.failures)


def test_abstaining_selector_separates_recall_from_answer_quality(target):
    report = evaluate(target.KnowledgeBase(select=lambda question, hits: None))
    assert report.hits / report.positives >= 0.9
    assert report.correct == 0 and report.refused == report.negatives and not report.passed
    assert len(report.failures) == report.positives
    assert any("hotel-north" in failure and "north/TRAVEL@2:" in failure for failure in report.failures)
