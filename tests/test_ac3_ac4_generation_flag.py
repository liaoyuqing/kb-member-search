"""验收 3、4：生成式回答开关的两种状态。

- 验收 3：开关关闭时生成模型调用次数为 0；
- 验收 4：开关开启时每条生成回答都写入复核队列。

两条都用替身记录调用与写入，不对真实模型网关发出任何请求。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AiReviewQueue

from .fakes import FakeModelGateway, FakeReviewSink
from .helpers import post_search, seed_corpus

QUESTIONS = ("发票怎么开", "服务怎么预约", "会员可以开发票吗", "续费怎么操作", "会员开通后多久生效")


@pytest.fixture()
def seeded(client: TestClient, session: Session) -> TestClient:
    seed_corpus(session)
    return client


@pytest.fixture()
def doubles(client: TestClient, session: Session):
    """注入 S5-GW 的两个替身，并把虚构语料写进同一份 schema。"""

    seed_corpus(session)
    gateway = FakeModelGateway()
    sink = FakeReviewSink()
    client.app.state.model_gateway = gateway
    client.app.state.review_sink = sink
    return client, gateway, sink


# ---------- 验收 3：开关关闭 ----------


def test_ac3_gen_disabled_makes_zero_model_calls(doubles, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("KB_MEMBER_GEN_ENABLED", raising=False)
    client, gateway, sink = doubles
    for question in QUESTIONS:
        resp = post_search(client, question)
        assert resp.status_code == 200
        payload = resp.json()
        assert "answer" not in payload
        assert payload.get("answer_generated") in (False, None)
    assert gateway.call_count == 0, "开关关闭时生成模型调用次数必须为 0"
    assert sink.count == 0


@pytest.mark.parametrize("value", ["0", "false", "off", "no", ""])
def test_ac3_explicit_off_values_make_zero_model_calls(doubles, monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("KB_MEMBER_GEN_ENABLED", value)
    client, gateway, sink = doubles
    resp = post_search(client, "发票怎么开")
    assert resp.status_code == 200
    assert gateway.call_count == 0
    assert sink.count == 0


def test_ac3_gen_disabled_writes_no_review_rows(doubles, session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KB_MEMBER_GEN_ENABLED", "false")
    client, gateway, sink = doubles
    for question in QUESTIONS:
        post_search(client, question)
    total = session.execute(select(func.count()).select_from(AiReviewQueue)).scalar_one()
    assert total == 0
    assert gateway.call_count == 0


# ---------- 验收 4：开关开启 ----------


@pytest.mark.parametrize("value", ["1", "true", "on", "yes"])
def test_ac4_gen_enabled_writes_one_review_row_per_answer(doubles, session: Session, monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("KB_MEMBER_GEN_ENABLED", value)
    client, gateway, sink = doubles
    for question in QUESTIONS:
        resp = post_search(client, question)
        assert resp.status_code == 200
        payload = resp.json()
        assert payload["answer_generated"] is True
        assert payload["answer"]
    assert gateway.call_count == len(QUESTIONS), "每条生成回答都应经过一次模型调用"
    assert sink.count == len(QUESTIONS), "每条生成回答都必须写入复核队列"
    written = [record.question for record in sink.records]
    assert written == list(QUESTIONS)


def test_ac4_review_row_persisted_to_database(client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """不注入替身时，复核队列默认写进本服务的 ai_review_queue 表。"""

    monkeypatch.setenv("KB_MEMBER_GEN_ENABLED", "1")
    gateway = FakeModelGateway()
    client.app.state.model_gateway = gateway
    client.app.state.review_sink = None
    seed_corpus(session)

    for question in QUESTIONS[:3]:
        resp = post_search(client, question)
        assert resp.status_code == 200
        assert resp.json()["answer_generated"] is True

    rows = session.execute(select(AiReviewQueue)).scalars().all()
    assert len(rows) == 3
    assert {row.question for row in rows} == set(QUESTIONS[:3])
    assert all(row.source == "member_kb_search" for row in rows)
    assert all(row.status == "pending" for row in rows)
    assert all(len(row.citations) >= 1 for row in rows)


def test_ac4_refused_answer_writes_nothing(doubles, session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """网关侧证据不足拒答时不产生生成回答，也不写复核队列。"""

    monkeypatch.setenv("KB_MEMBER_GEN_ENABLED", "1")
    client, gateway, sink = doubles
    gateway.refuse = True
    resp = post_search(client, "发票怎么开")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload.get("answer_generated") is False
    assert "answer" not in payload
    assert sink.count == 0
    assert session.execute(select(func.count()).select_from(AiReviewQueue)).scalar_one() == 0


def test_ac4_citation_outside_evidence_is_dropped(doubles, monkeypatch: pytest.MonkeyPatch) -> None:
    """引用了非本次证据（可能是内部空间）时，该生成回答不采用、不写队列。"""

    monkeypatch.setenv("KB_MEMBER_GEN_ENABLED", "1")
    client, gateway, sink = doubles
    gateway.cite_unknown = True
    resp = post_search(client, "发票怎么开")
    assert resp.status_code == 200
    assert resp.json().get("answer_generated") is False
    assert sink.count == 0
