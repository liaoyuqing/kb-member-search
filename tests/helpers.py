"""测试共用辅助函数：写入虚构语料、发起 HTTP 请求。"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.corpus import all_chunks

from .factories import ORG_ID, SITE_ID, make_chunk, make_space

SPACE_VISIBILITY = {
    "member_faq": ("会员常见问题", "member", "faq"),
    "member_service": ("会员服务说明", "member", "service"),
    "internal_ops": ("内部运营手册", "internal", "space"),
}


def seed_corpus(session: Session) -> dict[str, object]:
    spaces = {}
    for key, (name, visibility, space_type) in SPACE_VISIBILITY.items():
        spaces[key] = make_space(session, name=name, visibility=visibility, space_type=space_type)
    chunks = {}
    for item in all_chunks():
        chunk = make_chunk(
            session,
            spaces[item["space"]],
            title=item["title"],
            section=item["section"],
            summary=item["summary"],
        )
        chunks[chunk.id] = item
    session.commit()
    return {"spaces": spaces, "chunks": chunks}


def post_search(client: TestClient, question: str, **overrides) -> object:
    payload = {"question": question}
    payload.update(overrides)
    return client.post("/api/kb/member/search", json=payload)
