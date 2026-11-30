"""ORM 模型：业务表统一含 id/org_id/site_id/创建与软删除字段。"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from .constants import EMBEDDING_DIM


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """所有业务表基类。"""


class BusinessColumns:
    """统一业务字段。"""

    id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    site_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


class KbSpace(BusinessColumns, Base):
    """知识空间：空间级可见性决定其下所有片段能否被会员检索到。"""

    __tablename__ = "kb_spaces"

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    space_type: Mapped[str] = mapped_column(String(32), nullable=False, default="space")
    visibility: Mapped[str] = mapped_column(String(16), nullable=False, default="member")

    documents: Mapped[list["KbDocument"]] = relationship(back_populates="space")


class KbDocument(BusinessColumns, Base):
    """知识文档。"""

    __tablename__ = "kb_documents"

    space_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("kb_spaces.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)

    space: Mapped[KbSpace] = relationship(back_populates="documents")
    chunks: Mapped[list["KbChunk"]] = relationship(back_populates="document")


class KbChunk(BusinessColumns, Base):
    """知识片段：检索返回的最小单位。"""

    __tablename__ = "kb_chunks"

    space_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("kb_spaces.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("kb_documents.id", ondelete="CASCADE"), nullable=False
    )
    section: Mapped[str] = mapped_column(String(160), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_ref: Mapped[str] = mapped_column(String(300), nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM), nullable=True)

    document: Mapped[KbDocument] = relationship(back_populates="chunks")


Index("ix_kb_spaces_visibility", KbSpace.visibility)
Index("ix_kb_chunks_space_scope", KbChunk.space_id, KbChunk.org_id, KbChunk.site_id)


class AiReviewQueue(BusinessColumns, Base):
    """AI 复核队列：每条生成回答都必须落一条，供运营抽检。"""

    __tablename__ = "ai_review_queue"

    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer_text: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    model_name: Mapped[str] = mapped_column(String(80), nullable=False)
    source: Mapped[str] = mapped_column(String(40), nullable=False, default="member_kb_search")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    reviewer_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    member_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    question_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    snippet_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
