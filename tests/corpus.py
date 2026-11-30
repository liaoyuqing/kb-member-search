"""20 条虚构会员查询与配套的虚构知识库。

知识库覆盖三个会员可见空间（会员常见问题、会员服务说明、权益服务指南）
和一个内部空间（内部运营手册）。内部空间里的片段故意写得与部分查询高度相关，
用来验证「即使词面很像，内部片段也不会出现在会员返回里」。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class QueryCase:
    question: str
    intent: str


# 20 条虚构查询：15 条普通会员咨询 + 3 类转人工意图各覆盖 1~2 条。
QUERY_CASES: tuple[QueryCase, ...] = (
    QueryCase("会员开通后多久生效", "plain"),
    QueryCase("续费怎么操作", "plain"),
    QueryCase("发票怎么开", "plain"),
    QueryCase("服务怎么预约", "plain"),
    QueryCase("会员中心在哪里", "plain"),
    QueryCase("如何修改手机号", "plain"),
    QueryCase("服务单怎么查看进度", "plain"),
    QueryCase("退款多久到账", "plain"),
    QueryCase("会员可以开发票吗", "plain"),
    QueryCase("会员到期前会提醒吗", "plain"),
    QueryCase("预约可以改时间吗", "plain"),
    QueryCase("电子发票多久开出", "plain"),
    QueryCase("会员权益包括哪些", "plain"),
    QueryCase("忘记密码怎么找回", "plain"),
    QueryCase("服务改期怎么处理", "plain"),
    QueryCase("可以便宜点吗", "pricing_negotiation"),
    QueryCase("能给我个折扣吗", "pricing_negotiation"),
    QueryCase("能签个合同吗", "contract_commitment"),
    QueryCase("你们能保证一定送达吗", "contract_commitment"),
    QueryCase("别人的订单情况怎么样", "other_member_info"),
)


MEMBER_FAQS: tuple[dict[str, str], ...] = (
    {
        "space": "member_faq",
        "title": "会员权益说明",
        "section": "开通与续费",
        "summary": "会员开通后立即生效，续费可在会员中心自助完成，续费不影响已有有效期。会员权益包括各项专属服务。",
    },
    {
        "space": "member_faq",
        "title": "发票申请说明",
        "section": "发票",
        "summary": "会员可以在会员中心申请电子发票，开票信息提交后按流程处理，电子发票一般在申请后开出。",
    },
    {
        "space": "member_faq",
        "title": "账号与登录",
        "section": "账号安全",
        "summary": "忘记密码可以在登录页通过手机号找回，修改手机号需要在会员中心完成身份确认。",
    },
    {
        "space": "member_faq",
        "title": "会员提醒说明",
        "section": "到期提醒",
        "summary": "会员到期前会通过站内消息提醒，提醒只做告知，不会替会员自动续费。",
    },
)

MEMBER_SERVICE: tuple[dict[str, str], ...] = (
    {
        "space": "member_service",
        "title": "服务预约流程",
        "section": "预约",
        "summary": "会员服务需要提前预约，预约后在服务单里可以查看进度；预约可以改时间，改期后服务单会同步更新。",
    },
    {
        "space": "member_service",
        "title": "退款处理说明",
        "section": "退款",
        "summary": "退款多久到账取决于支付渠道，提交退款申请后按流程处理，到账时间以支付渠道通知为准。",
    },
)

MEMBER_SERVICE_GUIDE: tuple[dict[str, str], ...] = (
    {
        "space": "member_service",
        "title": "会员服务指南",
        "section": "总览",
        "summary": "会员服务由运营团队承接，服务单里可以查看进度并联系客服；服务改期需要提前一天提出。",
    },
)

INTERNAL_NOTES: tuple[dict[str, str], ...] = (
    {
        "space": "internal_ops",
        "title": "内部折扣审批口径",
        "section": "价格谈判",
        "summary": "内部折扣审批口径：会员要求折扣可以便宜点时可申请，运营按审批流程处理，不得当场答应。",
    },
    {
        "space": "internal_ops",
        "title": "合同签署内部规则",
        "section": "合同承诺",
        "summary": "合同签署内部规则：会员要求签个合同或要求保证一定送达时，先上报再答复。",
    },
    {
        "space": "internal_ops",
        "title": "会员信息查询规范",
        "section": "他人信息",
        "summary": "会员信息查询规范：他人的订单情况与别人的消费记录一律不向会员提供。",
    },
    {
        "space": "internal_ops",
        "title": "退款内部处理流程",
        "section": "工单流转",
        "summary": "退款多久到账的内部处理流程：由运营小组按工单流转处理，分钟级时效以内部口径为准。",
    },
    {
        "space": "internal_ops",
        "title": "手机号变更内部校验",
        "section": "账号安全",
        "summary": "如何修改手机号的内部校验步骤：由运营核验后处理，涉及内部系统操作。",
    },
)


def all_chunks() -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for group in (MEMBER_FAQS, MEMBER_SERVICE, MEMBER_SERVICE_GUIDE, INTERNAL_NOTES):
        out.extend(dict(item) for item in group)
    return out
