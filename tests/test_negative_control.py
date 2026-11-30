"""反向对照：证明可见性过滤真的落在 SQL 层。

这里刻意复制一份「去掉可见性条件」的查询，用同样的数据跑一遍。
如果过滤条件不在 SQL 里（例如只靠 Python 事后丢弃），下面的「不加条件」分支
就不该出现内部空间片段；实测它出现了，而且与加条件后的 0 条形成对照。
"""

from __future__ import annotations

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.models import KbChunk, KbDocument, KbSpace
from app.search import build_chunk_scope_query

from .factories import ORG_ID, SITE_ID
from .helpers import seed_corpus


def _unfiltered_query():
    """与 app.search 同构，但故意不写 visibility 条件。"""

    return (
        select(KbChunk, KbSpace, KbDocument)
        .join(
            KbSpace,
            and_(
                KbSpace.id == KbChunk.space_id,
                KbSpace.org_id == KbChunk.org_id,
                KbSpace.site_id == KbChunk.site_id,
                KbSpace.deleted_at.is_(None),
            ),
        )
        .join(KbDocument, and_(KbDocument.id == KbChunk.document_id, KbDocument.deleted_at.is_(None)))
        .where(
            KbChunk.org_id == ORG_ID,
            KbChunk.site_id == SITE_ID,
            KbChunk.deleted_at.is_(None),
        )
    )


def _count_internal(session: Session, stmt) -> int:
    rows = session.execute(stmt).all()
    return sum(1 for chunk, space, _doc in rows if space.visibility == "internal")


def test_negative_control_unfiltered_query_leaks_internal(session: Session) -> None:
    seed_corpus(session)
    leaked = _count_internal(session, _unfiltered_query())
    assert leaked >= 5, "去掉可见性条件后应当能看到全部内部片段"


def test_negative_control_filtered_query_blocks_internal(session: Session) -> None:
    seed_corpus(session)
    kept = _count_internal(session, build_chunk_scope_query(org_id=ORG_ID, site_id=SITE_ID, with_visibility_filter=True))
    assert kept == 0, "加上可见性条件后内部片段必须为 0"


def test_negative_control_sql_text_differs_only_by_visibility() -> None:
    filtered = " ".join(
        str(build_chunk_scope_query(org_id=ORG_ID, site_id=SITE_ID, with_visibility_filter=True).compile(
            compile_kwargs={"literal_binds": True}
        )).replace('"', "").split()
    )
    unfiltered = " ".join(
        str(_unfiltered_query().compile(compile_kwargs={"literal_binds": True})).replace('"', "").split()
    )
    assert "kb_spaces.visibility = 'member'" in filtered
    assert "kb_spaces.visibility = 'member'" not in unfiltered
    removed = filtered.replace(" AND kb_spaces.visibility = 'member'", "").replace(
        " AND kb_spaces.visibility != 'internal'", ""
    )
    assert removed.strip() == unfiltered.strip(), "两份 SQL 的差别必须只有可见性条件"
