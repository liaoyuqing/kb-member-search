"""匹配判定与排序。

说明：片段候选已由数据库层完成可见性过滤，这里只做相关度判断，不承担任何可见性逻辑。
- 词面重合度：问题里的 token（中文单字 + 双字、英文与数字单词）在片段标题、小节、摘要、
  空间名中的覆盖率；
- 向量相似度：SQL 查询里 pgvector 余弦距离算出的 1 - 距离；
- 综合分 = 0.4 × 词面重合度 + 0.6 × 向量相似度；
- 最高综合分 < KB_MIN_MATCH_SCORE 视为「没有足够相关片段」，matched=false。
"""

from __future__ import annotations

from ..embeddings import tokenize
from ..search import ChunkHit


def lexical_overlap(question: str, hit: ChunkHit) -> float:
    q = set(tokenize(question))
    if not q:
        return 0.0
    haystack = " ".join([hit.title, hit.section, hit.summary, hit.space_name])
    body = set(tokenize(haystack))
    if not body:
        return 0.0
    return len(q & body) / len(q)


def score_hit(question: str, hit: ChunkHit) -> float:
    return 0.4 * lexical_overlap(question, hit) + 0.6 * max(0.0, hit.vector_similarity)


def rank_hits(question: str, hits: list[ChunkHit]) -> list[tuple[float, ChunkHit]]:
    scored = [(score_hit(question, h), h) for h in hits]
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored


def best_score(question: str, hits: list[ChunkHit]) -> float:
    scored = rank_hits(question, hits)
    return scored[0][0] if scored else 0.0
