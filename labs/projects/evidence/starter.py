"""首版：单版本文档按行查找原短语，选择器只能确认首条。"""

import re
from collections import Counter
from collections.abc import Sequence
from datetime import date

from fastapi import FastAPI

from labs.projects.evidence.domain import (
    POLICIES, SNAPSHOT, Answer, Hit, Policy, SelectionError, Selector, cite, first, http_app,
)


class KnowledgeBase:
    def __init__(
        self,
        policies: Sequence[Policy] = POLICIES,
        *,
        as_of: date = SNAPSHOT,
        k: int = 3,
        threshold: float = 0.62,
        select: Selector = first,
    ):
        if not 1 <= k <= 10 or not 0 <= threshold <= 1:
            raise ValueError("k 应在 1..10，threshold 应在 0..1")
        self.k = k
        self.threshold = threshold
        self.select = select
        # 仅办理能确定版本的制度。多次发文的同一制度交给人工核定。
        published = [doc for doc in policies if doc.effective <= as_of]
        counts = Counter((doc.tenant, doc.code) for doc in published)
        self.documents = [
            doc for doc in published
            if counts[doc.tenant, doc.code] == 1 and (doc.expires is None or as_of < doc.expires)
        ]

    def search(self, tenant: str, question: str) -> tuple[Hit, ...]:
        phrase = question.strip()
        if not phrase:
            return ()
        hits = []
        for doc in self.documents:
            if doc.tenant != tenant:
                continue
            for line in re.finditer(r"[^\r\n]+", doc.text):
                if phrase in line.group():
                    hits.append(Hit(cite(doc, *line.span()), 1.0, (phrase,)))
                    if len(hits) == self.k:
                        return tuple(hits)
        return tuple(hits)

    def ask(self, tenant: str, question: str) -> Answer:
        hits = self.search(tenant, question)
        if not hits:
            return Answer()
        try:
            selected = self.select(question, hits)
        except (SelectionError, TimeoutError):
            return Answer()
        citation = hits[0].citation
        if selected != citation.source_id:
            return Answer()
        return Answer("answered", citation.quote, citation)


def create_app(service: KnowledgeBase | None = None) -> FastAPI:
    return http_app(service if service is not None else KnowledgeBase())


if __name__ == "__main__":
    from labs.projects.evidence.evaluate import run

    raise SystemExit(run(KnowledgeBase))
