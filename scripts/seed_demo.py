"""虚构演示数据初始化脚本。

用法（连接串只从环境变量读）：
    KB_DATABASE_URL=... python scripts/seed_demo.py

脚本会先清空演示租户在四张表里的数据，再写入虚构语料：
三个会员可见空间（会员常见问题、会员服务说明、权益服务指南）和一个内部空间（内部运营手册）。
全部为虚构内容，不含任何真实客户名称、真实个人信息或真实金额。
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import delete  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.constants import VISIBILITY_INTERNAL, VISIBILITY_MEMBER  # noqa: E402
from app.db import create_engine_from_url, create_session_factory  # noqa: E402
from app.embeddings import embed_text  # noqa: E402
from app.models import AiReviewQueue, KbChunk, KbDocument, KbSpace  # noqa: E402
from app.settings import load_settings  # noqa: E402

SPACES = [
    ("会员常见问题", "faq", VISIBILITY_MEMBER),
    ("会员服务说明", "service", VISIBILITY_MEMBER),
    ("权益服务指南", "space", VISIBILITY_MEMBER),
    ("内部运营手册", "space", VISIBILITY_INTERNAL),
]

DOCS = [
    ("会员常见问题", "会员权益说明", "开通与续费", "会员开通后立即生效，续费可在会员中心自助完成，续费不影响已有有效期。会员权益包括各项专属服务。"),
    ("会员常见问题", "发票申请说明", "发票", "会员可以在会员中心申请电子发票，开票信息提交后按流程处理，电子发票一般在申请后开出。"),
    ("会员常见问题", "账号与登录", "账号安全", "忘记密码可以在登录页通过手机号找回，修改手机号需要在会员中心完成身份确认。"),
    ("会员常见问题", "会员提醒说明", "到期提醒", "会员到期前会通过站内消息提醒，提醒只做告知，不会替会员自动续费。"),
    ("会员服务说明", "服务预约流程", "预约", "会员服务需要提前预约，预约后在服务单里可以查看进度；预约可以改时间，改期后服务单会同步更新。"),
    ("会员服务说明", "退款处理说明", "退款", "退款到账时间取决于支付渠道，提交退款申请后按流程处理，到账时间以支付渠道通知为准。"),
    ("权益服务指南", "会员服务指南", "总览", "会员服务由运营团队承接，服务单里可以查看进度并联系客服；服务改期需要提前一天提出。"),
    ("内部运营手册", "内部折扣审批口径", "价格谈判", "内部折扣审批口径：会员要求折扣时可以申请，运营按审批流程处理，不得当场答应。"),
    ("内部运营手册", "合同签署内部规则", "合同承诺", "合同签署内部规则：会员要求签合同或要求保证一定送达时，先上报再答复。"),
    ("内部运营手册", "会员信息查询规范", "他人信息", "会员信息查询规范：他人的订单情况与别人的消费记录一律不向会员提供。"),
]


def seed(session: Session, org_id: uuid.UUID, site_id: uuid.UUID) -> dict[str, int]:
    for model in (AiReviewQueue, KbChunk, KbDocument, KbSpace):
        session.execute(delete(model).where(model.org_id == org_id, model.site_id == site_id))
    session.flush()

    spaces: dict[str, KbSpace] = {}
    for name, space_type, visibility in SPACES:
        space = KbSpace(org_id=org_id, site_id=site_id, name=name, space_type=space_type, visibility=visibility)
        session.add(space)
        session.flush()
        spaces[name] = space

    counts = {"spaces": len(spaces), "chunks": 0, "internal_chunks": 0}
    for space_name, title, section, summary in DOCS:
        space = spaces[space_name]
        document = KbDocument(org_id=org_id, site_id=site_id, space_id=space.id, title=title)
        session.add(document)
        session.flush()
        session.add(
            KbChunk(
                org_id=org_id,
                site_id=site_id,
                space_id=space.id,
                document_id=document.id,
                section=section,
                summary=summary,
                content=summary,
                source_ref="kb://demo/" + uuid.uuid5(uuid.NAMESPACE_URL, space_name + "/" + title).hex[:8],
                embedding=embed_text(summary + " " + section + " " + title),
            )
        )
        counts["chunks"] += 1
        if space.visibility == VISIBILITY_INTERNAL:
            counts["internal_chunks"] += 1
    session.commit()
    return counts


def main() -> int:
    settings = load_settings(require_database=True)
    engine = create_engine_from_url(settings.database_url or "")
    factory = create_session_factory(engine)
    with factory() as session:
        counts = seed(session, uuid.UUID(settings.default_org_id), uuid.UUID(settings.default_site_id))
    engine.dispose()
    print("演示数据写入完成：空间 {spaces} 个，片段 {chunks} 条（其中内部空间片段 {internal_chunks} 条）".format(**counts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
