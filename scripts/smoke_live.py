"""关键路径冒烟：连真实 PostgreSQL 16 起一次请求，核对会员检索与转人工。

用法（连接串只从环境变量读，脚本内不含任何凭据）：
    KB_DATABASE_URL=... python scripts/smoke_live.py

成功时输出一行 SMOKE_OK 与三个观测值，退出码 0：
    SMOKE_OK member_snippets=<片段数> internal=<内部片段数> handoff=<意图>
数据库未配置或不可达时输出 SMOKE_SKIP 需要 PostgreSQL 16 并以 0 退出，
不影响离线核对（离线示例见 scripts/offline_demo.py）。
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import func, select, text  # noqa: E402
from sqlalchemy.exc import SQLAlchemyError  # noqa: E402

from app.constants import VISIBILITY_INTERNAL  # noqa: E402
from app.db import create_engine_from_url, create_session_factory  # noqa: E402
from app.models import KbChunk, KbDocument, KbSpace  # noqa: E402
from app.settings import load_settings  # noqa: E402

MEMBER_QUESTION = "发票怎么开"
HANDOFF_QUESTION = "可以便宜点吗"
EXPECTED_INTENT = "pricing_negotiation"
SKIP_MESSAGE = "SMOKE_SKIP 需要 PostgreSQL 16"


def _skip() -> int:
    print(SKIP_MESSAGE)
    return 0


def _internal_titles(factory) -> set[tuple[str, str]]:
    """内部空间的（文档标题, 小节），用于核对返回片段有没有内部内容。"""

    with factory() as session:
        rows = session.execute(
            select(KbDocument.title, KbChunk.section)
            .join(KbChunk, KbChunk.document_id == KbDocument.id)
            .join(KbSpace, KbSpace.id == KbChunk.space_id)
            .where(KbSpace.visibility == VISIBILITY_INTERNAL)
        ).all()
    return {(row[0], row[1]) for row in rows}


def _ensure_schema(engine) -> None:
    """库存在但没建表时，就地跑一次迁移，让冒烟脚本在空库上也能一条命令跑通。"""

    with engine.connect() as conn:
        present = conn.execute(text("select to_regclass('public.kb_chunks')")).scalar()
    if present is not None:
        return
    from alembic import command  # noqa: PLC0415
    from alembic.config import Config  # noqa: PLC0415

    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    command.upgrade(config, "head")


def main() -> int:
    settings = load_settings(require_database=False)
    if not settings.database_url:
        return _skip()

    try:
        engine = create_engine_from_url(settings.database_url)
        with engine.connect() as conn:
            conn.execute(select(1))
    except SQLAlchemyError:
        return _skip()

    _ensure_schema(engine)

    factory = create_session_factory(engine)
    with factory() as session:
        chunk_count = session.execute(select(func.count()).select_from(KbChunk)).scalar_one()
    if not chunk_count:
        from scripts.seed_demo import seed  # noqa: PLC0415

        with factory() as session:
            seed(session, uuid.UUID(settings.default_org_id), uuid.UUID(settings.default_site_id))

    from fastapi.testclient import TestClient  # noqa: PLC0415

    from app.main import build_app  # noqa: PLC0415

    app = build_app(settings)
    internal = _internal_titles(factory)

    with TestClient(app) as client:
        member = client.post("/api/kb/member/search", json={"question": MEMBER_QUESTION})
        handoff = client.post("/api/kb/member/search", json={"question": HANDOFF_QUESTION})

    if member.status_code != 200 or handoff.status_code != 200:
        print("SMOKE_FAIL status=%s/%s" % (member.status_code, handoff.status_code))
        return 1

    snippets = member.json().get("snippets") or []
    intents = handoff.json().get("handoff_intents") or []
    leaked = [item for item in snippets if (item.get("title"), item.get("section")) in internal]

    if not snippets:
        print("SMOKE_FAIL member_snippets=0")
        return 1
    if leaked:
        print("SMOKE_FAIL internal=%d" % len(leaked))
        return 1
    if EXPECTED_INTENT not in intents:
        print("SMOKE_FAIL handoff=%s" % (",".join(intents) or "none"))
        return 1

    print(
        "SMOKE_OK member_snippets=%d internal=%d handoff=%s"
        % (len(snippets), len(leaked), EXPECTED_INTENT)
    )
    engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())