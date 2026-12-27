"""模型只选动作；查哪张订单、能否回答、如何措辞都由程序决定。"""

from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError


class DecisionError(Exception):
    """决策服务不可用，由适配器标明可安全转人工的故障。"""


class Suggestion(BaseModel):
    status: Literal["answered", "handoff"]
    answer: str
    steps: list[str]


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["lookup_order", "answer", "handoff"]


_ORDERS = {("alice", "A100"): "已发货", ("bob", "B200"): "待发货"}


def lookup_order(user: str, order_id: str) -> str | None:
    """用用户和订单号联合查询，不区分无权与不存在。"""
    return _ORDERS.get((user, order_id))


# 输入是问题和本次查询的观察结果，输出是待校验的 JSON 文本。
Decide = Callable[[str, str | None], str]
Lookup = Callable[[str, str], str | None]


def offline_decide(question: str, order_status: str | None) -> str:
    if "退款" in question or not any(word in question for word in ("物流", "到哪", "发货")):
        return '{"action":"handoff"}'
    if order_status is None:
        return '{"action":"lookup_order"}'
    return '{"action":"answer"}'


def suggest(
    user: str,
    order_id: str,
    question: str,
    *,
    decide: Decide = offline_decide,
    lookup: Lookup = lookup_order,
    max_steps: int = 3,
) -> Suggestion:
    """每轮消耗一次决策预算。steps 只记录执行的动作，含兜底的转人工。"""
    steps: list[str] = []
    order_status = None
    for _ in range(max_steps):
        try:
            raw = decide(question, order_status)
            action = Action.model_validate_json(raw).action
        except (ValidationError, DecisionError):
            # 校验失败或策略调用失败：不把模型原文或异常写进回复。
            break

        if action == "lookup_order":
            steps.append(action)
            order_status = lookup(user, order_id)
            if order_status is None:
                break
        elif action == "answer" and order_status is not None:
            steps.append(action)
            return Suggestion(
                status="answered", answer=f"订单 {order_id}：{order_status}。", steps=steps
            )
        else:  # 主动转人工，或试图跳过查询直接回答
            break

    steps.append("handoff")
    return Suggestion(status="handoff", answer="暂时无法自动答复，请转人工客服。", steps=steps)
