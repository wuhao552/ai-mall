"""T-05：agent 迁移与约束的真实 PostgreSQL 测试。

默认 pytest 不依赖 PostgreSQL；设置 `AGENT_TEST_DATABASE_URL` 后启用本模块。
每个测试模块在测试库内创建独立随机 schema，测试结束后只删除该 schema。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import IntegrityError

AI_AGENT_ROOT = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = os.getenv("AGENT_TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="需要设置 AGENT_TEST_DATABASE_URL 后运行真实 PostgreSQL 迁移测试",
)


@dataclass(frozen=True, slots=True)
class AgentTestSchema:
    schema: str
    database_url: str = field(repr=False)
    engine: Engine


def _run_alembic(database_url: str, *args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["AGENT_DATABASE_URL"] = database_url
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=AI_AGENT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _url_with_schema(base_url: str, schema: str) -> str:
    url = make_url(base_url).update_query_dict({"options": f"-csearch_path={schema}"})
    return url.render_as_string(hide_password=False)


def _assert_integrity_error(engine: Engine, statement: str, params: dict[str, object]) -> None:
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(text(statement), params)


@pytest.fixture(scope="module")
def agent_schema() -> Iterator[AgentTestSchema]:
    raw_url = TEST_DATABASE_URL
    assert raw_url is not None
    parsed = make_url(raw_url)
    if parsed.get_backend_name() != "postgresql" or parsed.drivername != "postgresql+psycopg":
        pytest.fail("AGENT_TEST_DATABASE_URL 必须使用 postgresql+psycopg://。")
    if parsed.database in {"agent", "commerce"}:
        pytest.fail("真实 PostgreSQL 测试禁止连接 agent/commerce 业务数据库。")

    schema = f"agent_it_{uuid.uuid4().hex[:12]}"
    admin_engine = create_engine(raw_url, pool_pre_ping=True)
    with admin_engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    schema_url = _url_with_schema(raw_url, schema)
    engine = create_engine(schema_url, pool_pre_ping=True)
    try:
        yield AgentTestSchema(schema=schema, database_url=schema_url, engine=engine)
    finally:
        engine.dispose()
        with admin_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        admin_engine.dispose()


@pytest.fixture(scope="module")
def migrated_schema(agent_schema: AgentTestSchema) -> AgentTestSchema:
    result = _run_alembic(agent_schema.database_url, "upgrade", "head")
    assert result.returncode == 0, "alembic upgrade head 失败"
    return agent_schema


def test_upgrade_head_is_idempotent_and_creates_the_five_table_contract(
    migrated_schema: AgentTestSchema,
) -> None:
    second = _run_alembic(migrated_schema.database_url, "upgrade", "head")
    assert second.returncode == 0, "重复执行 alembic upgrade head 失败"
    current = _run_alembic(migrated_schema.database_url, "current")
    assert current.returncode == 0, "alembic current 失败"
    assert "0002_agent_core_tables (head)" in current.stdout

    with migrated_schema.engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        table_names = set(inspect(connection).get_table_names())
        index_names = set(
            connection.execute(
                text("SELECT indexname FROM pg_indexes WHERE schemaname = current_schema()")
            ).scalars()
        )
        constraint_names = set(
            connection.execute(
                text(
                    "SELECT conname FROM pg_constraint "
                    "WHERE connamespace = current_schema()::regnamespace"
                )
            ).scalars()
        )
    assert version == "0002_agent_core_tables"
    assert "alembic_version" in table_names
    assert table_names - {"alembic_version"} == {
        "conversations",
        "messages",
        "memory_facts",
        "proactive_actions",
        "processed_events",
    }
    assert {
        "ix_conversations_customer_last_message",
        "ix_conversations_merchant_last_message",
        "ix_memory_facts_subject_status",
        "uq_memory_facts_active_subject_fact",
        "ix_proactive_actions_subject_status",
        "ix_proactive_actions_status_scheduled",
        "ix_processed_events_processed_at",
        "ix_messages_conversation_created",
        "uq_messages_conversation_client_message",
    } <= index_names
    assert {
        "ck_conversations_subject_binding",
        "ck_conversations_channel",
        "ck_conversations_status",
        "ck_messages_role",
        "ck_messages_parts_array",
        "ck_messages_meta_object",
        "ck_memory_facts_subject_type",
        "ck_memory_facts_status",
        "ck_memory_facts_sensitivity",
        "ck_memory_facts_confidence",
        "ck_proactive_actions_subject_type",
        "ck_proactive_actions_status",
        "ck_proactive_actions_payload_object",
        "ck_processed_events_event_type_not_empty",
        "ck_processed_events_outcome_not_empty",
        "proactive_actions_dedupe_key_key",
        "messages_conversation_id_fkey",
    } <= constraint_names


def test_conversation_message_constraints_and_cascade(migrated_schema: AgentTestSchema) -> None:
    engine = migrated_schema.engine
    customer_id = uuid.uuid4()
    conversation_id = uuid.uuid4()
    second_conversation_id = uuid.uuid4()
    message_id = uuid.uuid4()
    client_message_id = uuid.uuid4()

    _assert_integrity_error(
        engine,
        "INSERT INTO conversations (id, channel) VALUES (:id, 'shopping')",
        {"id": uuid.uuid4()},
    )
    _assert_integrity_error(
        engine,
        "INSERT INTO conversations (id, channel) VALUES (:id, 'merchant')",
        {"id": uuid.uuid4()},
    )
    _assert_integrity_error(
        engine,
        "INSERT INTO conversations (id, channel, customer_id, merchant_id) "
        "VALUES (:id, 'shopping', :customer_id, :merchant_id)",
        {"id": uuid.uuid4(), "customer_id": customer_id, "merchant_id": uuid.uuid4()},
    )

    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO conversations (id, channel, customer_id) "
                "VALUES (:id, 'shopping', :customer_id)"
            ),
            {"id": conversation_id, "customer_id": customer_id},
        )
        connection.execute(
            text(
                "INSERT INTO conversations (id, channel, customer_id) "
                "VALUES (:id, 'shopping', :customer_id)"
            ),
            {"id": second_conversation_id, "customer_id": customer_id},
        )
        connection.execute(
            text(
                "INSERT INTO messages "
                "(id, conversation_id, role, parts, meta, client_message_id) "
                "VALUES (:id, :conversation_id, 'user', '[]'::jsonb, '{}'::jsonb, "
                ":client_message_id)"
            ),
            {
                "id": message_id,
                "conversation_id": conversation_id,
                "client_message_id": client_message_id,
            },
        )

    _assert_integrity_error(
        engine,
        "INSERT INTO messages (id, conversation_id, role) VALUES (:id, :conversation_id, 'system')",
        {"id": uuid.uuid4(), "conversation_id": conversation_id},
    )
    _assert_integrity_error(
        engine,
        "INSERT INTO messages (id, conversation_id, role, parts, meta) "
        "VALUES (:id, :conversation_id, 'assistant', CAST(:parts AS jsonb), '{}'::jsonb)",
        {
            "id": uuid.uuid4(),
            "conversation_id": conversation_id,
            "parts": json.dumps({"not": "an array"}),
        },
    )
    _assert_integrity_error(
        engine,
        "INSERT INTO messages (id, conversation_id, role, parts, meta) "
        "VALUES (:id, :conversation_id, 'assistant', '[]'::jsonb, CAST(:meta AS jsonb))",
        {
            "id": uuid.uuid4(),
            "conversation_id": conversation_id,
            "meta": json.dumps(["not", "an object"]),
        },
    )
    _assert_integrity_error(
        engine,
        "INSERT INTO messages "
        "(id, conversation_id, role, parts, meta, client_message_id) "
        "VALUES (:id, :conversation_id, 'user', '[]'::jsonb, '{}'::jsonb, :client_message_id)",
        {
            "id": uuid.uuid4(),
            "conversation_id": conversation_id,
            "client_message_id": client_message_id,
        },
    )

    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO messages "
                "(id, conversation_id, role, parts, meta, client_message_id) "
                "VALUES (:id, :conversation_id, 'user', '[]'::jsonb, '{}'::jsonb, "
                ":client_message_id)"
            ),
            {
                "id": uuid.uuid4(),
                "conversation_id": second_conversation_id,
                "client_message_id": client_message_id,
            },
        )
        connection.execute(
            text("DELETE FROM conversations WHERE id = :id"),
            {"id": conversation_id},
        )
        remaining = connection.execute(
            text("SELECT count(*) FROM messages WHERE conversation_id = :conversation_id"),
            {"conversation_id": conversation_id},
        ).scalar_one()
    assert remaining == 0


def test_memory_proactive_and_event_constraints(migrated_schema: AgentTestSchema) -> None:
    engine = migrated_schema.engine
    subject_id = uuid.uuid4()
    fact_id = uuid.uuid4()
    source_id = uuid.uuid4()

    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO memory_facts "
                "(id, subject_type, subject_id, fact_key, value, source_type, source_id) "
                "VALUES (:id, 'CUSTOMER', :subject_id, 'budget_max_minor', "
                "CAST(:value AS jsonb), 'MESSAGE', :source_id)"
            ),
            {
                "id": fact_id,
                "subject_id": subject_id,
                "value": json.dumps({"amount": 10000}),
                "source_id": source_id,
            },
        )
    _assert_integrity_error(
        engine,
        "INSERT INTO memory_facts "
        "(id, subject_type, subject_id, fact_key, value, source_type, source_id) "
        "VALUES (:id, 'CUSTOMER', :subject_id, 'budget_max_minor', "
        "CAST(:value AS jsonb), 'MESSAGE', :source_id)",
        {
            "id": uuid.uuid4(),
            "subject_id": subject_id,
            "value": json.dumps({"amount": 20000}),
            "source_id": source_id,
        },
    )
    _assert_integrity_error(
        engine,
        "INSERT INTO memory_facts "
        "(id, subject_type, subject_id, fact_key, value, confidence, source_type, source_id) "
        "VALUES (:id, 'CUSTOMER', :subject_id, 'confidence_bad', '1'::jsonb, 2.0, "
        "'MESSAGE', :source_id)",
        {"id": uuid.uuid4(), "subject_id": uuid.uuid4(), "source_id": source_id},
    )
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE memory_facts SET status = 'INVALIDATED' WHERE id = :id"),
            {"id": fact_id},
        )
        connection.execute(
            text(
                "INSERT INTO memory_facts "
                "(id, subject_type, subject_id, fact_key, value, source_type, source_id) "
                "VALUES (:id, 'CUSTOMER', :subject_id, 'budget_max_minor', "
                "CAST(:value AS jsonb), 'MESSAGE', :source_id)"
            ),
            {
                "id": uuid.uuid4(),
                "subject_id": subject_id,
                "value": json.dumps({"amount": 15000}),
                "source_id": source_id,
            },
        )

    dedupe_key = uuid.uuid4().hex
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO proactive_actions "
                "(id, subject_type, subject_id, trigger_type, dedupe_key, status) "
                "VALUES (:id, 'CUSTOMER', :subject_id, 'cart_abandoned', :dedupe_key, "
                "'SCHEDULED')"
            ),
            {
                "id": uuid.uuid4(),
                "subject_id": subject_id,
                "dedupe_key": dedupe_key,
            },
        )
    _assert_integrity_error(
        engine,
        "INSERT INTO proactive_actions "
        "(id, subject_type, subject_id, trigger_type, dedupe_key, status) "
        "VALUES (:id, 'CUSTOMER', :subject_id, 'price_changed', :dedupe_key, 'SCHEDULED')",
        {
            "id": uuid.uuid4(),
            "subject_id": subject_id,
            "dedupe_key": dedupe_key,
        },
    )
    _assert_integrity_error(
        engine,
        "INSERT INTO proactive_actions "
        "(id, subject_type, subject_id, trigger_type, dedupe_key, status) "
        "VALUES (:id, 'CUSTOMER', :subject_id, 'price_changed', :dedupe_key, 'BOGUS')",
        {
            "id": uuid.uuid4(),
            "subject_id": subject_id,
            "dedupe_key": uuid.uuid4().hex,
        },
    )
    _assert_integrity_error(
        engine,
        "INSERT INTO proactive_actions "
        "(id, subject_type, subject_id, trigger_type, dedupe_key, status, payload) "
        "VALUES (:id, 'CUSTOMER', :subject_id, 'price_changed', :dedupe_key, "
        "'SCHEDULED', CAST(:payload AS jsonb))",
        {
            "id": uuid.uuid4(),
            "subject_id": subject_id,
            "dedupe_key": uuid.uuid4().hex,
            "payload": json.dumps(["not", "an", "object"]),
        },
    )

    event_id = uuid.uuid4()
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO processed_events (event_id, event_type, outcome) "
                "VALUES (:event_id, 'price.changed', 'processed')"
            ),
            {"event_id": event_id},
        )
    _assert_integrity_error(
        engine,
        "INSERT INTO processed_events (event_id, event_type, outcome) "
        "VALUES (:event_id, 'price.changed', 'processed')",
        {"event_id": event_id},
    )
