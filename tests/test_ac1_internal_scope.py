"""验收 1：20 条虚构查询的返回中，内部空间片段数必须为 0。

判据不只看接口返回，还逐条把返回里的「出处」与库里内部空间片段的出处做交集，
确保内部内容即便换了表述也不会漏出。
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import KbChunk, KbSpace

from .corpus import QUERY_CASES
from .helpers import post_search, seed_corpus


def test_ac1_twenty_queries_return_zero_internal_snippets(client: TestClient, session: Session) -> None:
    seed_corpus(session)

    internal_refs = set(
        session.execute(
            select(KbChunk.source_ref).join(KbSpace, KbSpace.id == KbChunk.space_id).where(KbSpace.visibility == "internal")
        )
        .scalars()
        .all()
    )
    assert len(internal_refs) >= 5, "虚构语料应当包含足量内部片段用于对照"

    total_internal = 0
    queries_checked = 0
    for case in QUERY_CASES:
        resp = post_search(client, case.question)
        assert resp.status_code == 200, (case.question, resp.text)
        snippets = resp.json()["snippets"]
        assert len(snippets) <= 3, "最多返回 3 条片段"
        leaked = [s for s in snippets if s["source"] in internal_refs]
        total_internal += len(leaked)
        queries_checked += 1

    assert queries_checked == 20, "必须覆盖 20 条虚构查询"
    assert total_internal == 0, "内部空间片段数必须为 0"


def test_ac1_internal_snippet_never_returned_even_when_wording_matches(client: TestClient, session: Session) -> None:
    """内部片段与问题词面高度重合时也不应出现。"""

    seed_corpus(session)
    for question in ("可以便宜点吗", "退款多久到账", "如何修改手机号"):
        resp = post_search(client, question)
        assert resp.status_code == 200
        payload = resp.json()
        joined = " ".join(s["summary"] for s in payload["snippets"])
        assert "内部" not in joined
        assert "审批口径" not in joined
        assert "内部校验步骤" not in joined
        assert "内部处理流程" not in joined


def test_ac1_response_shape(client: TestClient, session: Session) -> None:
    seed_corpus(session)
    resp = post_search(client, "发票怎么开")
    assert resp.status_code == 200
    payload = resp.json()
    assert set(["matched", "handoff_suggested", "snippets"]).issubset(payload.keys())
    first = payload["snippets"][0]
    assert set(["title", "section", "summary", "source"]) == set(first.keys())
