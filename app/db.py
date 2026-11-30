"""数据库引擎与会话工厂。"""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


def create_engine_from_url(url: str) -> Engine:
    """建立引擎；连接串只来自环境变量。"""

    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5, future=True)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)


def get_session(request: Request) -> Iterator[Session]:
    """FastAPI 依赖：每个请求一个数据库会话。"""

    factory: sessionmaker[Session] = request.app.state.session_factory
    session = factory()
    try:
        yield session
    finally:
        session.close()
