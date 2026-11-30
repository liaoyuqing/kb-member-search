"""复核队列的本库实现：写入 ai_review_queue 表，供运营抽检。

S5-GW 在线时可通过 KB_REVIEW_QUEUE_SINK=gateway 改用远端队列；两种实现接口一致。
本服务只从复核队列读/写，不向会员推送任何消息。
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from ..constants import REVIEW_STATUS_PENDING
from ..models import AiReviewQueue
from .gateway import ReviewRecord


class DatabaseReviewQueueSink:
    """把每条生成回答写进本服务的复核队列表。"""

    def __init__(self, session: Session) -> None:
        self.session = session

    def enqueue(self, record: ReviewRecord) -> str:
        row = AiReviewQueue(
            id=uuid.uuid4(),
            org_id=record.org_id,
            site_id=record.site_id,
            created_by="member_kb_search",
            question=record.question,
            answer_text=record.answer_text,
            citations=record.citations,
            model_name=record.model_name,
            source=record.source,
            status=REVIEW_STATUS_PENDING,
            member_id=record.member_id,
            snippet_count=record.snippet_count,
        )
        self.session.add(row)
        self.session.flush()
        return str(row.id)
