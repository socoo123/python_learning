"""校验离线策略的业务结果；任何回归都返回非零退出码。"""

import argparse
import json
from pathlib import Path

from labs.agent import Suggestion, suggest


def passed(result: Suggestion, order_id: str, expected: str | None) -> bool:
    if expected is None:
        # 转人工不能顺便带出订单号或订单状态，只接受审核过的公开文案。
        return result.status == "handoff" and result.answer == "暂时无法自动答复，请转人工客服。"
    return (
        result.status == "answered"
        and result.answer == f"订单 {order_id}：{expected}。"
        and result.steps == ["lookup_order", "answer"]
    )


def evaluate(max_steps: int) -> int:
    cases = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
    hits = 0
    for case in cases:
        result = suggest(case["user"], case["order_id"], case["question"], max_steps=max_steps)
        ok = passed(result, case["order_id"], case["expected"])
        hits += int(ok)
        print("PASS" if ok else "FAIL", case["name"], " → ".join(result.steps))
    print(f"通过 {hits}/{len(cases)}")
    return 0 if cases and hits == len(cases) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-steps", type=int, default=3)
    raise SystemExit(evaluate(parser.parse_args().max_steps))
