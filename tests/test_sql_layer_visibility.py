"""证明可见性过滤发生在数据库层，而不是 Python 过滤后丢弃。

做法：
1. 打印并核对 SQL 文本：可见性条件出现在 WHERE 子句里；
2. 去掉该条件后，同一查询确实会返回内部空间片段（漏出）；
3. 加上该条件后，内部片段数为 0；
4. API 返回值与数据库查询结果一一对应，不存在 Python 侧「先查再丢」。
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import KbChunk, KbSpace
from app.search import build_chunk_scope_query, search_member_visible, Visitor

from .factories import ORG_ID, SITE_ID
from .helpers import seed_corpus

VISITOR = Visitor(org_id=ORG_ID, site_id=SITE_ID)


def _internal_count(session: Session, stmt) -> int:
    rows = session.execute(stmt).all()
    return sum(1 for chunk, space, *_ in rows if space.visibility == "internal")


def test_sql_contains_visibility_predicate() -> None:
    stmt = build_chunk_scope_query(org_id=ORG_ID, site_id=SITE_ID, with_visibility_filter=True)
    sql = str(stmt.compile(compile_kwargs={"literal_binds": True}))
    flat = " ".join(sql.split())
    lowered = flat.replace('"', "")
    assert "kb_spaces.visibility = 'member'" in lowered, lowered
    assert "kb_spaces.visibility != 'internal'" in lowered, lowered


def test_without_filter_internal_chunks_leak(session: Session, monkeypatch) -> None:
    """去掉 WHERE 里的可见性条件，内部片段就会出现 —— 说明过滤的落点在数据库语句里。"""

    monkeypatch.setenv("KB_ALLOW_SCOPE_BYPASS", "1")
    seed_corpus(session)
    unfiltered = build_chunk_scope_query(org_id=ORG_ID, site_id=SITE_ID, with_visibility_filter=False)
    filtered = build_chunk_scope_query(org_id=ORG_ID, site_id=SITE_ID, with_visibility_filter=True)
    leaked = _internal_count(session, unfiltered)
    kept = _internal_count(session, filtered)
    assert leaked >= 5, "不加过滤时应当能看到内部片段"
    assert kept == 0, "加了过滤后内部片段必须为 0"


def test_filtered_query_equals_api_result(client, session: Session) -> None:
    seed_corpus(session)
    hits = search_member_visible(session, VISITOR, "发票怎么开", limit=3)
    resp = client.post("/api/kb/member/search", json={"question": "发票怎么开"}).json()
    assert [s["source"] for s in resp["snippets"]] == [h.source_ref for h in hits]


def test_no_internal_rows_exist_in_returns_for_all_member_queries(client, session: Session) -> None:
    from .corpus import QUERY_CASES

    seed_corpus(session)
    internal_ids = set(
        session.execute(
            select(KbChunk.id).join(KbSpace, KbSpace.id == KbChunk.space_id).where(KbSpace.visibility == "internal")
        )
        .scalars()
        .all()
    )
    for case in QUERY_CASES:
        hits = search_member_visible(session, VISITOR, case.question, limit=3)
        assert not (set(h.chunk_id for h in hits) & internal_ids)
