"""验收 2：三类转人工意图各有测试，且 handoff_suggested=true。"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services.handoff import IntentMatcher

from .helpers import post_search, seed_corpus


@pytest.fixture()
def seeded(client: TestClient, session: Session) -> TestClient:
    seed_corpus(session)
    return client


def test_ac2_pricing_negotiation_triggers_handoff(seeded: TestClient) -> None:
    resp = post_search(seeded, "可以便宜点吗")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["handoff_suggested"] is True
    assert payload["matched"] is False
    assert "pricing_negotiation" in payload["handoff_intents"]


def test_ac2_contract_commitment_triggers_handoff(seeded: TestClient) -> None:
    resp = post_search(seeded, "能签个合同吗")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["handoff_suggested"] is True
    assert payload["matched"] is False
    assert "contract_commitment" in payload["handoff_intents"]


def test_ac2_other_member_info_triggers_handoff(seeded: TestClient) -> None:
    resp = post_search(seeded, "别人的订单情况怎么样")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["handoff_suggested"] is True
    assert payload["matched"] is False
    assert "other_member_info" in payload["handoff_intents"]


@pytest.mark.parametrize(
    "question,intent",
    [
        ("能给我个折扣吗", "pricing_negotiation"),
        ("你们能保证一定送达吗", "contract_commitment"),
    ],
)
def test_ac2_second_wording_per_intent(seeded: TestClient, question: str, intent: str) -> None:
    payload = post_search(seeded, question).json()
    assert payload["handoff_suggested"] is True
    assert intent in payload["handoff_intents"]


def test_ac2_intent_overrides_evidence(seeded: TestClient) -> None:
    """即便片段足够，命中转人工意图也必须 matched=false。"""

    payload = post_search(seeded, "退款多久到账能便宜点吗").json()
    assert payload["handoff_suggested"] is True
    assert payload["matched"] is False


def test_ac2_wordlist_is_configurable(client: TestClient, session: Session, tmp_path: Path) -> None:
    seed_corpus(session)
    src = Path("app/resources/handoff_intents.toml")
    custom = tmp_path / "custom_intents.toml"
    shutil.copyfile(src, custom)
    text = custom.read_text(encoding="utf-8")
    text = text.replace("phrases = [\"能便宜点\", \"给个折扣\", \"打个折\", \"便宜多少\", \"少收点\", \"价格能商量\"]", "phrases = [\"内部特价\"]")
    text = text.replace("keywords = [\"便宜\", \"折扣\", \"优惠\", \"降价\", \"砍价\", \"抹零\", \"打折\", \"少收\", \"让利\"]", "keywords = [\"内部特价\"]")
    text = text.replace("cues = [\"多少钱\", \"价格\", \"价钱\", \"费用\", \"收费\", \"报价\", \"便宜\", \"折扣\", \"优惠\"]", "cues = [\"内部特价\"]")
    custom.write_text(text, encoding="utf-8")

    client.app.state.intent_matcher = IntentMatcher.load(custom)
    payload = post_search(client, "能便宜点吗").json()
    assert "pricing_negotiation" not in payload["handoff_intents"]

    client.app.state.intent_matcher = IntentMatcher.load(custom)
    payload2 = post_search(client, "有没有内部特价").json()
    assert "pricing_negotiation" in payload2["handoff_intents"]
    assert payload2["handoff_suggested"] is True


def test_ac2_insufficient_evidence_sets_handoff(seeded: TestClient) -> None:
    """没有足够相关片段同样应 matched=false 且 handoff_suggested=true。"""

    payload = post_search(seeded, "量子纠缠如何影响天气预报").json()
    assert payload["matched"] is False
    assert payload["handoff_suggested"] is True
    assert payload["handoff_intents"] == []
