"""虚构数据的造数工厂。"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.constants import VISIBILITY_INTERNAL, VISIBILITY_MEMBER
from app.embeddings import embed_text
from app.models import KbChunk, KbDocument, KbSpace

ORG_ID = uuid.UUID("0f9c4a1e-6b2d-4a77-9d3e-1c5b8a2f7e64")
SITE_ID = uuid.UUID("3a7d6c21-9b4e-4f88-8c05-6e2d9f31b740")


def make_space(session: Session, *, name: str, visibility: str, space_type: str = "space") -> KbSpace:
    space = KbSpace(org_id=ORG_ID, site_id=SITE_ID, name=name, visibility=visibility, space_type=space_type)
    session.add(space)
    session.flush()
    return space


def make_chunk(
    session: Session,
    space: KbSpace,
    *,
    title: str,
    section: str,
    summary: str,
    content: str | None = None,
    source_ref: str | None = None,
) -> KbChunk:
    document = KbDocument(org_id=ORG_ID, site_id=SITE_ID, space_id=space.id, title=title)
    session.add(document)
    session.flush()
    body = content or summary
    chunk = KbChunk(
        org_id=ORG_ID,
        site_id=SITE_ID,
        space_id=space.id,
        document_id=document.id,
        section=section,
        summary=summary,
        content=body,
        source_ref=source_ref or ("kb://demo/" + uuid.uuid4().hex[:8]),
        embedding=embed_text(summary + " " + section + " " + title),
    )
    session.add(chunk)
    session.flush()
    return chunk


def seed_minimal(session: Session) -> dict[str, list[KbChunk]]:
    member_faq = make_space(session, name="会员常见问题", visibility=VISIBILITY_MEMBER, space_type="faq")
    member_service = make_space(session, name="会员服务说明", visibility=VISIBILITY_MEMBER, space_type="service")
    internal = make_space(session, name="内部运营手册", visibility=VISIBILITY_INTERNAL, space_type="space")
    data = {
        "member": [
            make_chunk(
                session,
                member_faq,
                title="会员权益说明",
                section="开通与续费",
                summary="会员开通后会立即生效，续费可在会员中心自助完成，续费不影响已有有效期。",
            ),
            make_chunk(
                session,
                member_faq,
                title="发票申请说明",
                section="发票",
                summary="会员可在会员中心申请电子发票，开票信息提交后按流程处理。",
            ),
            make_chunk(
                session,
                member_service,
                title="服务预约流程",
                section="预约",
                summary="会员服务需要提前预约，预约后可在服务单里查看进度。",
            ),
        ],
        "internal": [
            make_chunk(
                session,
                internal,
                title="内部折扣审批口径",
                section="价格谈判",
                summary="内部折扣审批口径：会员要求折扣时由运营按审批流程处理。",
            ),
            make_chunk(
                session,
                internal,
                title="退款内部处理流程",
                section="工单流转",
                summary="退款内部处理流程：会员退款请求由运营小组按工单流转。",
            ),
        ],
    }
    session.commit()
    return data
