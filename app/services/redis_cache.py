"""Redis 缓存（可选）。

Redis 只做「同问同判」的短时缓存：把命中结论缓存到 KB_CACHE_TTL_SECONDS 秒。
它不参与可见性过滤（过滤永远在 SQL 层完成），只缓存判定结论与片段出处，
不缓存完整答案正文。没有配置 KB_REDIS_URL 时缓存自动跳过。
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

logger = logging.getLogger(__name__)

_PREFIX = "kb:member:match:"


class NullCache:
    def get(self, key: str) -> Any | None:
        return None

    def set(self, key: str, value: Any, ttl: int) -> None:
        return None


class RedisCache:
    def __init__(self, client: Any) -> None:
        self.client = client

    @classmethod
    def from_url(cls, url: str) -> "RedisCache":
        import redis

        return cls(redis.Redis.from_url(url, decode_responses=True, socket_connect_timeout=3))

    @staticmethod
    def make_key(org_id: str, site_id: str, question: str) -> str:
        digest = hashlib.blake2b(question.strip().lower().encode("utf-8"), digest_size=16).hexdigest()
        return _PREFIX + str(org_id) + ":" + str(site_id) + ":" + digest

    def get(self, key: str) -> Any | None:
        try:
            raw = self.client.get(key)
        except Exception as exc:
            logger.warning("redis get failed: %s", type(exc).__name__)
            return None
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except (TypeError, ValueError):
            return None

    def set(self, key: str, value: Any, ttl: int) -> None:
        try:
            self.client.set(key, json.dumps(value, ensure_ascii=False), ex=ttl)
        except Exception as exc:
            logger.warning("redis set failed: %s", type(exc).__name__)
