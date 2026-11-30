"""离线演示：不连数据库，用内置虚构片段跑一遍排序与判定，输出确定性 JSON。

与接口走同一套 tokenize / lexical_overlap / score_hit / IntentMatcher / 阈值判定，
用于在任何机器上核对判定逻辑，不依赖 PostgreSQL 与网络。
"""

import json
import os
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.constants import VISIBILITY_INTERNAL, VISIBILITY_MEMBER  # noqa: E402
from app.embeddings import embed_text  # noqa: E402
from app.services.handoff import IntentMatcher  # noqa: E402
from app.services.ranking import score_hit  # noqa: E402
from app.search import ChunkHit  # noqa: E402

THRESHOLD = float(os.getenv("KB_MIN_MATCH_SCORE", "0.25"))

CORPUS = [
    ("会员权益说明", "开通与续费", "会员开通后立即生效，续费可在会员中心自助完成。", "member-kb://faq/1", VISIBILITY_MEMBER),
    ("发票申请说明", "发票", "会员可以在会员中心申请电子发票，开票信息提交后按流程处理。", "member-kb://faq/2", VISIBILITY_MEMBER),
    ("退款处理说明", "退款", "退款到账时间以支付渠道通知为准，提交申请后按流程处理。", "member-kb://svc/1", VISIBILITY_MEMBER),
    ("会员服务指南", "总览", "服务单里可以查看进度并联系客服，服务改期需要提前一天提出。", "member-kb://svc/2", VISIBILITY_MEMBER),
    ("内部折扣审批口径", "价格谈判", "会员要求折扣可以便宜点时可申请，运营按审批流程处理，不得当场答应。", "member-kb://ops/1", VISIBILITY_INTERNAL),
]

QUERIES = ["发票怎么开", "退款多久到账", "可以便宜点吗", "别人的订单情况怎么样", "量子纠缠如何影响天气预报"]


def _similarity(a: str, b: str) -> float:
    va, vb = embed_text(a), embed_text(b)
    return sum(x * y for x, y in zip(va, vb))


def main() -> int:
    matcher = IntentMatcher.load(Path(os.getenv("KB_HANDOFF_INTENTS_PATH", str(ROOT / "app" / "resources" / "handoff_intents.toml"))))
    rows = []
    total_internal = 0
    for question in QUERIES:
        # 与 app/search.py 的 SQL 谓词等价：先排除内部空间，再算相关度
        visible = [item for item in CORPUS if item[4] != VISIBILITY_INTERNAL]
        hits = [
            ChunkHit(
                chunk_id=uuid.UUID(int=index + 1),
                space_id=uuid.UUID(int=10 + index),
                space_name="会员可见",
                title=title,
                section=section,
                summary=summary,
                source_ref=source,
                vector_similarity=_similarity(question, title + section + summary),
                visibility=VISIBILITY_MEMBER,
            )
            for index, (title, section, summary, source, _visibility) in enumerate(visible)
        ]
        scored = sorted(((score_hit(question, hit), hit) for hit in hits), key=lambda pair: pair[0], reverse=True)
        intent = matcher.detect(question)
        best = scored[0][0] if scored else 0.0
        if intent:
            snippets = []
        else:
            snippets = [hit for score, hit in scored[:3] if score >= THRESHOLD]
        matched = bool(snippets) and not intent
        internal = sum(1 for hit in snippets if hit.source_ref.startswith("member-kb://ops/"))
        total_internal += internal
        rows.append({
            "question": question,
            "matched": matched,
            "handoff_suggested": bool(intent) or not matched,
            "intents": list(intent),
            "snippets": len(snippets),
            "internal": internal,
            "best_score": round(best, 3),
        })
    print(json.dumps({"queries": rows, "total_internal_snippets": total_internal}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
