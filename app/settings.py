"""运行配置：全部来自环境变量，代码里不写死任何连接串与密钥。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INTENTS_PATH = PROJECT_ROOT / "app" / "resources" / "handoff_intents.toml"

_TRUE_VALUES = {"1", "true", "yes", "on", "enabled"}

# 演示用租户与站点均为虚构 UUID。
DEFAULT_ORG_ID = "0f9c4a1e-6b2d-4a77-9d3e-1c5b8a2f7e64"
DEFAULT_SITE_ID = "3a7d6c21-9b4e-4f88-8c05-6e2d9f31b740"


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in _TRUE_VALUES


def env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw.strip())
    except ValueError:
        return default


def env_str(name: str, default: str | None = None) -> str | None:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip()


def gen_enabled() -> bool:
    """生成式回答开关：每次请求实时读取，便于按环境变量切换。"""

    return env_bool("KB_MEMBER_GEN_ENABLED", False)


@dataclass(frozen=True)
class Settings:
    """服务运行期配置快照。"""

    database_url: str | None
    redis_url: str | None
    cache_enabled: bool
    cache_ttl_seconds: int
    model_gateway_url: str | None
    model_name: str
    model_timeout_seconds: float
    review_queue_sink: str
    review_queue_url: str | None
    handoff_intents_path: str
    top_k: int
    min_match_score: float
    default_org_id: str
    default_site_id: str
    org_id_header: str
    site_id_header: str
    member_id_header: str
    max_question_length: int


def load_settings(require_database: bool = True) -> Settings:
    """从环境变量装配配置。"""

    database_url = env_str("KB_DATABASE_URL") or env_str("DATABASE_URL")
    if require_database and not database_url:
        raise RuntimeError(
            "缺少环境变量 KB_DATABASE_URL：请在运行环境中提供 PostgreSQL 16 + pgvector 连接串。"
        )
    review_queue_sink = (env_str("KB_REVIEW_QUEUE_SINK", "database") or "database").lower()
    if review_queue_sink not in {"database", "gateway"}:
        raise RuntimeError("环境变量 KB_REVIEW_QUEUE_SINK 只允许 database 或 gateway。")
    intents_path = (
        env_str("KB_HANDOFF_INTENTS_PATH", str(DEFAULT_INTENTS_PATH)) or str(DEFAULT_INTENTS_PATH)
    )
    return Settings(
        database_url=database_url,
        redis_url=env_str("KB_REDIS_URL"),
        cache_enabled=env_bool("KB_CACHE_ENABLED", True),
        cache_ttl_seconds=env_int("KB_CACHE_TTL_SECONDS", 60),
        model_gateway_url=env_str("KB_MODEL_GATEWAY_URL"),
        model_name=env_str("KB_MODEL_NAME", "kb-answer-model") or "kb-answer-model",
        model_timeout_seconds=env_float("KB_MODEL_TIMEOUT_SECONDS", 20.0),
        review_queue_sink=review_queue_sink,
        review_queue_url=env_str("KB_REVIEW_QUEUE_URL"),
        handoff_intents_path=intents_path,
        top_k=env_int("KB_SEARCH_TOP_K", 3),
        min_match_score=env_float("KB_MIN_MATCH_SCORE", 0.25),
        default_org_id=env_str("KB_DEFAULT_ORG_ID", DEFAULT_ORG_ID) or DEFAULT_ORG_ID,
        default_site_id=env_str("KB_DEFAULT_SITE_ID", DEFAULT_SITE_ID) or DEFAULT_SITE_ID,
        org_id_header=env_str("KB_ORG_ID_HEADER", "X-Org-Id") or "X-Org-Id",
        site_id_header=env_str("KB_SITE_ID_HEADER", "X-Site-Id") or "X-Site-Id",
        member_id_header=env_str("KB_MEMBER_ID_HEADER", "X-Member-Id") or "X-Member-Id",
        max_question_length=env_int("KB_MAX_QUESTION_LENGTH", 500),
    )
