"""应用装配。"""

from __future__ import annotations

import logging

from fastapi import FastAPI

from .api.routes import router
from .db import create_engine_from_url, create_session_factory
from .services.gateway import HttpModelGateway, HttpReviewQueueSink
from .services.handoff import IntentMatcher
from .services.redis_cache import NullCache, RedisCache
from .settings import Settings, load_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def build_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings(require_database=True)
    app = FastAPI(
        title="会员侧知识检索",
        version="1.0.0",
        description="只在会员可见空间里检索；命中转人工意图或证据不足时建议转人工。",
    )
    engine = create_engine_from_url(settings.database_url or "")
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    app.state.settings = settings
    app.state.intent_matcher = IntentMatcher.load(settings.handoff_intents_path)
    if settings.redis_url and settings.cache_enabled:
        app.state.cache = RedisCache.from_url(settings.redis_url)
    else:
        app.state.cache = NullCache()
    if settings.model_gateway_url:
        app.state.model_gateway = HttpModelGateway(settings.model_gateway_url, timeout=settings.model_timeout_seconds)
    else:
        app.state.model_gateway = None
    if settings.review_queue_url:
        app.state.review_sink = HttpReviewQueueSink(settings.review_queue_url)
    else:
        app.state.review_sink = None
    app.include_router(router)
    return app


app = build_app()
