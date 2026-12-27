"""只按人工标注的来源和原文计分，不用另一个模型裁判。"""

import argparse
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, TypeAdapter

from labs.projects.evidence.domain import POLICIES, Answer, Policy, Service, cite


class Expected(BaseModel):
    code: str
    version: int
    quote: str


class Case(BaseModel):
    id: str
    tenant: str
    question: str
    expected: Expected | None


CASES = TypeAdapter(tuple[Case, ...]).validate_json(Path(__file__).with_name("cases.json").read_bytes())


@dataclass(frozen=True)
class Report:
    positives: int
    negatives: int
    hits: int
    correct: int
    refused: int
    failures: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return (
            self.positives > 0 and self.negatives > 0
            and self.hits / self.positives >= 0.90
            and self.correct / self.positives >= 0.90
            and self.refused == self.negatives
        )


def evaluate(
    service: Service, cases: Sequence[Case] = CASES, *, policies: Sequence[Policy] = POLICIES
) -> Report:
    originals = {(doc.tenant, doc.code, doc.version): doc for doc in policies}
    positives = hits = correct = refused = 0
    failures = []
    for case in cases:
        candidates = service.search(case.tenant, case.question)
        result = service.ask(case.tenant, case.question)
        if case.expected is None:
            if result == Answer():
                refused += 1
                continue
            reason = "误答"
        else:
            positives += 1
            # 标注句在对应版本中唯一；从原始文档反推位置，不信任检索器自报的偏移。
            expected = case.expected
            doc = originals[case.tenant, expected.code, expected.version]
            start = doc.text.index(expected.quote)
            source = cite(doc, start, start + len(expected.quote))
            found = any(hit.citation == source for hit in candidates)
            hits += int(found)
            if found and result == Answer("answered", expected.quote, source):
                correct += 1
                continue
            reason = "选择或引用错误" if found else "未召回"
        trace = [f"{hit.citation.source_id}={hit.score:.3f}" for hit in candidates]
        actual = result.citation.source_id if result.citation else result.status
        failures.append(
            f"{case.id} [{reason}] {case.tenant}: {case.question}\n"
            f"  期望={case.expected} 候选={trace} 实际={actual} {result.answer!r}"
        )
    return Report(positives, len(cases) - positives, hits, correct, refused, tuple(failures))


def run(build: Callable[..., Service]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threshold", type=float, default=0.62)
    parser.add_argument("--k", type=int, default=3)
    args = parser.parse_args()
    report = evaluate(build(k=args.k, threshold=args.threshold))
    for failure in report.failures:
        print(failure)
    print(
        f"Hit@{args.k} {report.hits}/{report.positives}  "
        f"答对 {report.correct}/{report.positives}  拒答 {report.refused}/{report.negatives}"
    )
    return 0 if report.passed else 1
