"""Alembic 环境：连接串只从环境变量读，不在仓库里写死。"""

from __future__ import annotations

import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.models import Base  # noqa: E402

config = context.config

if config.config_file_name is not None:
    os.makedirs(Path(config.config_file_name).resolve().parent / "logs", exist_ok=True)
    fileConfig(config.config_file_name)

database_url = os.getenv("KB_DATABASE_URL") or os.getenv("DATABASE_URL")
if not database_url:
    raise RuntimeError("缺少环境变量 KB_DATABASE_URL，Alembic 无法连接数据库。")
config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # 迁移目标 schema 由环境变量 KB_MIGRATION_SCHEMA 指定（默认走连接串自带的 search_path）。
    # pgvector 扩展装在 public 下，必须把 public 一并放进 search_path 才能建 vector 列。
    migration_schema = os.getenv("KB_MIGRATION_SCHEMA")
    connect_args = {}
    if migration_schema:
        connect_args["options"] = "-csearch_path=" + migration_schema + ",public"
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        future=True,
        connect_args=connect_args,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
