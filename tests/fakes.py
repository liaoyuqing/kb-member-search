"""S5-GW 的测试替身：模型网关与复核队列，均记录调用次数与写入内容。"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.services.gateway import Citation, ModelAnswer, ReviewRecord


@dataclass
class FakeModelGateway:
    """记录调用次数的模型网关替身。

    默认按第一段被引用的证据生成回答，并引用全部传入的证据；
    refuse 为 True 时模拟网关侧「证据不足拒答」。
    """

    calls: list[dict] = field(default_factory=list)
    refuse: bool = False
    cite_unknown: bool = False

    @property
    def call_count(self) -> int:
        return len(self.calls)

    def answer(self, *, question: str, citations: list[Citation], model_name: str) -> ModelAnswer:
        self.calls.append({"question": question, "citations": list(citations), "model_name": model_name})
        if self.refuse:
            return ModelAnswer(text="", cited_chunk_ids=[], refuse=True, reason="insufficient_evidence")
        if self.cite_unknown:
            from uuid import uuid4

            return ModelAnswer(text="生成回答", cited_chunk_ids=[uuid4()], refuse=False)
        if not citations:
            return ModelAnswer(text="", cited_chunk_ids=[], refuse=True, reason="no_evidence")
        text = "根据知识库中的《" + citations[0].title + "》第" + citations[0].section + "节给出说明。"
        return ModelAnswer(text=text, cited_chunk_ids=[c.chunk_id for c in citations])


@dataclass
class FakeReviewSink:
    """记录写入内容的复核队列替身。"""

    records: list[ReviewRecord] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.records)

    def enqueue(self, record: ReviewRecord) -> str:
        from uuid import uuid4

        self.records.append(record)
        return str(uuid4())
