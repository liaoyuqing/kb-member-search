"""测试夹具。

测试固定连 PostgreSQL 16 + pgvector：连接串只从环境变量 KB_DATABASE_URL 读取，
未配置时整个测试套件直接报错退出，不会悄悄退回其它数据库。
每个测试用例在独立 schema 中建表，结束时销毁，保证互不影响、可反复运行。

所有夹具都挂在同一个 schema_engine 上（function 作用域），应用与会话指向同一份数据。
"""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.api.routes import router
from app.models import Base
from app.services.handoff import IntentMatcher
from app.settings import Settings, load_settings

ORG_ID = uuid.UUID("0f9c4a1e-6b2d-4a77-9d3e-1c5b8a2f7e64")
SITE_ID = uuid.UUID("3a7d6c21-9b4e-4f88-8c05-6e2d9f31b740")


def _base_url() -> str:
    url = os.getenv("KB_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not url:
        raise pytest.UsageError(
            "未设置环境变量 KB_DATABASE_URL：本套测试需要真实 PostgreSQL 16 + pgvector。"
        )
    return url


@pytest.fixture(scope="session")
def db_url() -> str:
    return _base_url()


@pytest.fixture()
def schema_engine(db_url):
    """每个用例一个独立 schema，用例结束销毁。"""

    schema = "kb_test_" + uuid.uuid4().hex[:12]
    admin = create_engine(db_url, future=True, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text("CREATE SCHEMA " + schema))
    engine = create_engine(
        db_url,
        future=True,
        isolation_level="AUTOCOMMIT",
        connect_args={"options": "-csearch_path=" + schema + ",public"},
    )
    with admin.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text("DROP SCHEMA " + schema + " CASCADE"))
        admin.dispose()


@pytest.fixture()
def settings() -> Settings:
    return load_settings(require_database=True)


@pytest.fixture()
def app_factory(schema_engine, settings):
    """按需构造应用；重复调用得到相互独立但共享同一 schema 的应用实例。"""

    def _build() -> FastAPI:
        application = FastAPI()
        application.state.engine = schema_engine
        application.state.session_factory = sessionmaker(
            bind=schema_engine, autoflush=False, expire_on_commit=False
        )
        application.state.settings = settings
        application.state.model_gateway = None
        application.state.review_sink = None
        application.state.intent_matcher = IntentMatcher.load(settings.handoff_intents_path)
        application.include_router(router)
        return application

    return _build


@pytest.fixture()
def app(app_factory):
    return app_factory()


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client


PURGE_TABLES = ("ai_review_queue", "kb_chunks", "kb_documents", "kb_spaces")


@pytest.fixture(autouse=True)
def clean_tables(app):
    """每个用例开头清空业务表，避免同一 schema 内不同用例互相串数据。"""

    with app.state.engine.connect() as conn:
        for table in PURGE_TABLES:
            conn.execute(text("DELETE FROM " + table))


@pytest.fixture()
def session(app):
    """与当前应用同一 schema 的会话，用于造数与核对落库结果。"""

    sess = app.state.session_factory()
    try:
        yield sess
    finally:
        sess.rollback()
        sess.close()
