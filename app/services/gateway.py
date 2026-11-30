"""依赖 S5-GW 的两个外部能力的客户端：模型回答编排与 AI 复核队列。

两处都走「协议 + 可替换实现」：线上走 HTTP 到 S5-GW，测试里注入替身并计数/计数写入。
任何实现都不得自行推送消息，也不得计算金额。
"""

from __future__ import annotations

import json
import logging
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Citation:
    chunk_id: UUID
    space_id: UUID
    title: str
    section: str
    source_ref: str


@dataclass
class ModelAnswer:
    text: str
    cited_chunk_ids: list[UUID]
    refuse: bool = False
    reason: str | None = None


@dataclass(frozen=True)
class ReviewRecord:
    org_id: UUID | None
    site_id: UUID | None
    question: str
    answer_text: str
    citations: list[dict[str, Any]]
    model_name: str
    source: str
    member_id: str | None
    snippet_count: int


class ModelGateway(Protocol):
    """S5-GW 问答编排接口。"""

    def answer(self, *, question: str, citations: list[Citation], model_name: str) -> ModelAnswer: ...


class ReviewQueueSink(Protocol):
    """S5-GW AI 复核队列写入接口。"""

    def enqueue(self, record: ReviewRecord) -> str: ...


class HttpModelGateway:
    """调用 S5-GW 的 /ai/qa/answer 做问答编排（强制引用、证据不足拒答由网关侧负责）。"""

    def __init__(self, base_url: str, timeout: float = 20.0, token: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.token = token

    def answer(self, *, question: str, citations: list[Citation], model_name: str) -> ModelAnswer:
        body = {
            "model": model_name,
            "question": question,
            "citations": [
                {
                    "id": str(c.chunk_id),
                    "space_id": str(c.space_id),
                    "title": c.title,
                    "section": c.section,
                    "source_ref": c.source_ref,
                }
                for c in citations
            ],
            "require_citation": True,
            "refuse_when_evidence_insufficient": True,
            "allow_amount_calculation": False,
        }
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            self.base_url + "/ai/qa/answer",
            data=data,
            headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + self.token} if self.token else {})},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # noqa: S310 - 地址来自环境变量
            payload = json.loads(resp.read().decode("utf-8"))
        cited = [UUID(item["chunk_id"]) for item in payload.get("citations", []) if item.get("chunk_id")]
        return ModelAnswer(
            text=str(payload.get("answer", "")),
            cited_chunk_ids=cited,
            refuse=bool(payload.get("refused", False)),
            reason=payload.get("reason"),
        )


class HttpReviewQueueSink:
    """调用 S5-GW 的 /ai/review-queue 写入复核队列。"""

    def __init__(self, base_url: str, timeout: float = 5.0, token: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.token = token

    def enqueue(self, record: ReviewRecord) -> str:
        body = {
            "source": record.source,
            "org_id": str(record.org_id) if record.org_id else None,
            "site_id": str(record.site_id) if record.site_id else None,
            "question": record.question,
            "answer_text": record.answer_text,
            "citations": record.citations,
            "model_name": record.model_name,
            "member_id": record.member_id,
            "snippet_count": record.snippet_count,
        }
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            self.base_url + "/ai/review-queue",
            data=data,
            headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + self.token} if self.token else {})},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # noqa: S310 - 地址来自环境变量
            payload = json.loads(resp.read().decode("utf-8"))
        return str(payload.get("id", ""))
