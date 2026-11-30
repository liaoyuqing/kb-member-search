"""会员侧知识检索接口：POST /api/kb/member/search。"""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ..db import get_session
from ..search import Visitor, search_member_visible
from ..services.gateway import Citation, ModelGateway, ReviewRecord, ReviewQueueSink
from ..services.handoff import IntentMatcher
from ..services.ranking import rank_hits
from ..services.review_queue import DatabaseReviewQueueSink
from ..settings import Settings, gen_enabled
from .schemas import MemberSearchRequest, MemberSearchResponse, SnippetOut

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/kb/member", tags=["kb-member"])


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_intent_matcher(request: Request) -> IntentMatcher:
    return request.app.state.intent_matcher


def _uuid_or(default: str, raw: str | None) -> uuid.UUID:
    if not raw:
        return uuid.UUID(default)
    try:
        return uuid.UUID(raw)
    except ValueError as exc:
        raise ValueError("非法 UUID: " + raw) from exc


def _resolve_model_gateway(request: Request) -> ModelGateway | None:
    return getattr(request.app.state, "model_gateway", None)


def _resolve_review_sink(request: Request, session: Session) -> ReviewQueueSink:
    sink = getattr(request.app.state, "review_sink", None)
    if sink is not None:
        return sink
    return DatabaseReviewQueueSink(session)


@router.post("/search", response_model=MemberSearchResponse, response_model_exclude_none=True)
def member_search(
    payload: MemberSearchRequest,
    request: Request,
    session: Session = Depends(get_session),
    x_org_id: str | None = Header(default=None),
    x_site_id: str | None = Header(default=None),
    x_member_id: str | None = Header(default=None),
) -> MemberSearchResponse | JSONResponse:
    settings = get_settings(request)
    org_id = _uuid_or(settings.default_org_id, x_org_id)
    site_id = _uuid_or(settings.default_site_id, x_site_id)
    question = payload.question
    if len(question) > settings.max_question_length:
        return JSONResponse(status_code=422, content={"detail": "question 超长"})

    visitor = Visitor(org_id=org_id, site_id=site_id, member_id=x_member_id, filter_enabled=True)
    hits = search_member_visible(session, visitor, question, limit=settings.top_k)
    ranked = rank_hits(question, hits)
    snippets = [
        SnippetOut(title=hit.title, section=hit.section, summary=hit.summary, source=hit.source_ref)
        for _, hit in ranked
    ]

    matcher: IntentMatcher = get_intent_matcher(request)
    intents = list(matcher.detect(question))
    handoff_reasons = ["intent:" + key for key in intents]

    top_score = ranked[0][0] if ranked else 0.0
    enough = top_score >= settings.min_match_score
    matched = bool(enough and not intents)
    if not enough:
        handoff_reasons.append("insufficient_evidence")
    handoff_suggested = bool(intents) or not enough

    response = MemberSearchResponse(
        matched=matched,
        handoff_suggested=handoff_suggested,
        snippets=snippets,
        handoff_intents=intents,
        handoff_reasons=handoff_reasons,
    )

    # 开关默认关闭：关闭时完全不调用模型网关，也不产生复核队列记录。
    if not gen_enabled():
        return response

    gateway = _resolve_model_gateway(request)
    if gateway is None:
        logger.warning("KB_MEMBER_GEN_ENABLED 已开启但未配置模型网关，跳过生成")
        return response

    citations = [
        Citation(
            chunk_id=hit.chunk_id,
            space_id=hit.space_id,
            title=hit.title,
            section=hit.section,
            source_ref=hit.source_ref,
        )
        for _, hit in ranked
    ]
    answer = gateway.answer(question=question, citations=citations, model_name=settings.model_name)

    allowed_ids = set(c.chunk_id for c in citations)
    unknown = [cid for cid in answer.cited_chunk_ids if cid not in allowed_ids]
    if answer.refuse or not answer.text.strip() or unknown:
        reason = answer.reason or ("citation_out_of_scope" if unknown else "empty_answer")
        logger.warning("生成回答未采用：%s", reason)
        response.answer = None
        response.answer_generated = False
        return response

    sink = _resolve_review_sink(request, session)
    record = ReviewRecord(
        org_id=org_id,
        site_id=site_id,
        question=question,
        answer_text=answer.text,
        citations=[
            {"chunk_id": str(c.chunk_id), "space_id": str(c.space_id), "source_ref": c.source_ref}
            for c in citations
            if c.chunk_id in set(answer.cited_chunk_ids)
        ],
        model_name=settings.model_name,
        source="member_kb_search",
        member_id=x_member_id,
        snippet_count=len(snippets),
    )
    queue_id = sink.enqueue(record)
    session.commit()

    response.answer = answer.text
    response.answer_generated = True
    response.citations = [str(cid) for cid in answer.cited_chunk_ids]
    try:
        response.review_queue_id = uuid.UUID(str(queue_id))
    except (ValueError, TypeError):
        response.review_queue_id = None
    return response
