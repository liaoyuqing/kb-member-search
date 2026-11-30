"""初始表结构：知识空间、文档、片段与 AI 复核队列。

Revision ID: 0001_initial_kb
Revises:
Create Date: 2026-11-30
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision = "0001_initial_kb"
down_revision = None
branch_labels = None
depends_on = None

EMBEDDING_DIM = 32


def _scope() -> list[sa.Column]:
    return [
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("site_id", postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_by", sa.String(64), nullable=False, server_default="system"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    ]


def _pk() -> list[sa.Column]:
    return [sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False)]


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "kb_spaces",
        *_pk(),
        *_scope(),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("space_type", sa.String(32), nullable=False, server_default="space"),
        sa.Column("visibility", sa.String(16), nullable=False, server_default="member"),
    )
    op.create_index("ix_kb_spaces_visibility", "kb_spaces", ["visibility"])

    op.create_table(
        "kb_documents",
        *_pk(),
        *_scope(),
        sa.Column("space_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("kb_spaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
    )

    op.create_table(
        "kb_chunks",
        *_pk(),
        *_scope(),
        sa.Column("space_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("kb_spaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("kb_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section", sa.String(160), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("source_ref", sa.String(300), nullable=False),
        sa.Column("embedding", Vector(EMBEDDING_DIM), nullable=True),
    )
    op.create_index("ix_kb_chunks_space_scope", "kb_chunks", ["space_id", "org_id", "site_id"])

    op.create_table(
        "ai_review_queue",
        *_pk(),
        *_scope(),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer_text", sa.Text(), nullable=False),
        sa.Column("citations", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("model_name", sa.String(80), nullable=False),
        sa.Column("source", sa.String(40), nullable=False, server_default="member_kb_search"),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("reviewer_note", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("member_id", sa.String(64), nullable=True),
        sa.Column("question_digest", sa.String(64), nullable=True),
        sa.Column("snippet_count", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_table("ai_review_queue")
    op.drop_index("ix_kb_chunks_space_scope", table_name="kb_chunks")
    op.drop_table("kb_chunks")
    op.drop_table("kb_documents")
    op.drop_index("ix_kb_spaces_visibility", table_name="kb_spaces")
    op.drop_table("kb_spaces")
