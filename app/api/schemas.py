"""请求与响应模型。"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class MemberSearchRequest(BaseModel):
    question: str = Field(..., max_length=500)

    @field_validator("question")
    @classmethod
    def question_not_blank(cls, value: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned:
            raise ValueError("question 不能为空")
        return cleaned


class SnippetOut(BaseModel):
    """一条片段：标题、小节、摘要、出处。"""

    title: str
    section: str
    summary: str
    source: str


class MemberSearchResponse(BaseModel):
    matched: bool
    handoff_suggested: bool
    snippets: list[SnippetOut]
    handoff_intents: list[str] = Field(default_factory=list)
    handoff_reasons: list[str] = Field(default_factory=list)
    answer: str | None = None
    answer_generated: bool = False
    citations: list[str] = Field(default_factory=list)
    review_queue_id: UUID | None = None
