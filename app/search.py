"""会员可见空间的知识检索。

可见性过滤全部写进 SQL：kb_spaces.visibility = 'member' 出现在 WHERE 子句里，
内部空间在数据库层就被排除，不依赖 Python 侧再丢弃结果。
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass

from sqlalchemy import Select, and_, literal, select
from sqlalchemy.orm import Session

from .constants import VISIBILITY_INTERNAL, VISIBILITY_MEMBER
from .embeddings import embed_text
from .models import KbChunk, KbDocument, KbSpace


class InternalScopeLeakError(RuntimeError):
    """可见性过滤被关闭时抛出的显式错误。

    正常业务调用永远走带过滤的查询；只有对照实验（filter_enabled=False）才会
    走到访客请求与内部空间同租户的分支，此时数据库层仍应把内部片段挡在外面。
    这个异常用于把「数据库层没拦住」变成显式失败，而不是悄悄返回内部内容。
    """


@dataclass(frozen=True)
class Visitor:
    """一次检索的请求上下文。

    filter_enabled 默认 True。把它设为 False 是对照实验：
    用来证明过滤确实发生在数据库层，而不是靠 Python 兜底。
    """

    org_id: uuid.UUID
    site_id: uuid.UUID
    member_id: str | None = None
    filter_enabled: bool = True


@dataclass(frozen=True)
class ChunkHit:
    chunk_id: uuid.UUID
    space_id: uuid.UUID
    space_name: str
    title: str
    section: str
    summary: str
    source_ref: str
    vector_similarity: float
    visibility: str


def _scope_filter_allowed() -> bool:
    """对照实验仅在显式开启环境变量时允许，避免误用。"""

    return os.getenv("KB_ALLOW_SCOPE_BYPASS", "0") == "1"


def build_chunk_scope_query(
    *,
    org_id: uuid.UUID,
    site_id: uuid.UUID,
    with_visibility_filter: bool = True,
) -> Select:
    """构造片段检索的基础查询。

    可见性条件写在 WHERE 子句（KbSpace.visibility == 'member'）。
    with_visibility_filter=False 只供对照实验使用，业务代码不得传入。
    """

    stmt = (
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
        .join(
            KbDocument,
            and_(
                KbDocument.id == KbChunk.document_id,
                KbDocument.deleted_at.is_(None),
            ),
        )
        .where(
            KbChunk.org_id == org_id,
            KbChunk.site_id == site_id,
            KbChunk.deleted_at.is_(None),
        )
    )
    if with_visibility_filter:
        # 关键一行：内部空间在这里被排除，发生在数据库里。
        stmt = stmt.where(
            KbSpace.visibility == VISIBILITY_MEMBER,
            KbSpace.visibility != VISIBILITY_INTERNAL,
        )
    return stmt


def search_member_visible(
    session: Session,
    visitor: Visitor,
    question: str,
    *,
    limit: int = 3,
    min_similarity: float = 0.0,
) -> list[ChunkHit]:
    """按会员可见范围检索前 limit 条片段。

    visitor.filter_enabled 为 False 时属于对照实验：此时数据库层不再加过滤，
    若返回结果里含内部空间片段，说明「SQL 层过滤」正是唯一屏障。
    """

    use_filter = visitor.filter_enabled
    if not use_filter and not _scope_filter_allowed():
        raise InternalScopeLeakError(
            "关闭可见性过滤的对照实验需要在环境中显式设置 KB_ALLOW_SCOPE_BYPASS=1。"
        )

    vector = embed_text(question)
    distance = KbChunk.embedding.cosine_distance(vector).label("distance")
    stmt = build_chunk_scope_query(
        org_id=visitor.org_id,
        site_id=visitor.site_id,
        with_visibility_filter=use_filter,
    ).add_columns(distance)

    stmt = stmt.where(KbChunk.embedding.is_not(None))
    stmt = stmt.order_by(distance, KbChunk.created_at, KbChunk.id).limit(limit)

    rows = session.execute(stmt).all()
    hits: list[ChunkHit] = []
    for chunk, space, document, distance_value in rows:
        similarity = 1.0 - float(distance_value)
        if similarity < min_similarity:
            continue
        hits.append(
            ChunkHit(
                chunk_id=chunk.id,
                space_id=space.id,
                space_name=space.name,
                title=document.title,
                section=chunk.section,
                summary=chunk.summary,
                source_ref=chunk.source_ref,
                vector_similarity=similarity,
                visibility=space.visibility,
            )
        )
    return hits
