"""按快照构建租户索引，按问题词项覆盖率打分，校验选中的原文。"""

import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
from datetime import date
from math import log

from fastapi import FastAPI

from labs.projects.evidence.domain import (
    POLICIES, SNAPSHOT, Answer, Citation, Hit, Policy, SelectionError, Selector, cite, first, http_app,
)


def active(policies: Sequence[Policy], as_of: date) -> Iterator[Policy]:
    latest: dict[tuple[str, str], Policy] = {}
    seen = set()
    for doc in policies:
        key = doc.tenant, doc.code
        if (key, doc.version) in seen:
            raise ValueError(f"重复的制度版本：{key} v{doc.version}")
        seen.add((key, doc.version))
        if doc.effective <= as_of and (key not in latest or doc.version > latest[key].version):
            latest[key] = doc
    # 最新版失效等同于制度下线，不能把旧版重新激活。
    for doc in latest.values():
        if doc.expires is None or as_of < doc.expires:
            yield doc


def sentences(doc: Policy) -> Iterator[Citation]:
    # 分号往往引出适用条件；与前文保留在同一条证据里。
    for match in re.finditer(r"[^。！？\r\n]+[。！？]?", doc.text):
        raw = match.group()
        if raw.strip():
            start = match.end() - len(raw.lstrip())
            end = match.start() + len(raw.rstrip())
            yield cite(doc, start, end)


def terms(text: str) -> frozenset[str]:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"请问|多少|多久|几天|什么时候|[的呢吗是要]", " ", text)
    result = set()
    for word in re.findall(r"[\u4e00-\u9fff]+|[a-z0-9]+", text):
        if word.isascii():
            result.add(word)
        else:
            result.update(word[i:i + 2] for i in range(len(word) - 1))
    return frozenset(result)


class Index:
    """每租户独立统计词项出现的条款数；外部语料不影响本租户分数。"""

    def __init__(self):
        self.rows: list[tuple[Citation, frozenset[str]]] = []
        self.df: Counter[str] = Counter()

    def add(self, citation: Citation) -> None:
        tokens = terms(citation.quote)
        self.rows.append((citation, tokens))
        self.df.update(tokens)

    def rank(self, question: str, threshold: float) -> list[Hit]:
        weights = {
            token: 1 + log((1 + len(self.rows)) / (1 + self.df[token]))
            for token in sorted(terms(question))
        }
        total = sum(weights.values())
        hits = []
        for citation, tokens in self.rows:
            matched = tuple(token for token in weights if token in tokens)
            if not matched:
                continue
            score = sum(weights[token] for token in matched) / total
            if score >= threshold:
                hits.append(Hit(citation, score, matched))
        hits.sort(key=lambda hit: (-hit.score, hit.citation.source_id))
        return hits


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
        self.indexes: dict[str, Index] = defaultdict(Index)
        for doc in active(policies, as_of):
            for citation in sentences(doc):
                self.indexes[doc.tenant].add(citation)

    def search(self, tenant: str, question: str) -> tuple[Hit, ...]:
        index = self.indexes.get(tenant)
        if not index:
            return ()
        return tuple(index.rank(question, self.threshold)[:self.k])

    def ask(self, tenant: str, question: str) -> Answer:
        hits = self.search(tenant, question)
        if not hits:
            return Answer()
        try:
            selected = self.select(question, hits)
        except (SelectionError, TimeoutError):
            return Answer()
        for hit in hits:
            source = hit.citation
            if source.source_id == selected:
                return Answer("answered", source.quote, source)
        return Answer()


def create_app(service: KnowledgeBase | None = None) -> FastAPI:
    return http_app(service if service is not None else KnowledgeBase())


if __name__ == "__main__":
    from labs.projects.evidence.evaluate import run

    raise SystemExit(run(KnowledgeBase))
