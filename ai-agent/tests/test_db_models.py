from sqlalchemy import CheckConstraint

from commerce_agent.db import models
from commerce_agent.db.base import Base

EXPECTED_COLUMNS = {
    "conversations": {
        "id",
        "channel",
        "customer_id",
        "merchant_id",
        "title",
        "status",
        "last_message_at",
        "created_at",
        "updated_at",
    },
    "messages": {
        "id",
        "conversation_id",
        "role",
        "parts",
        "meta",
        "client_message_id",
        "created_at",
    },
    "memory_facts": {
        "id",
        "subject_type",
        "subject_id",
        "fact_key",
        "value",
        "confidence",
        "source_type",
        "source_id",
        "status",
        "sensitivity",
        "expires_at",
        "created_at",
        "updated_at",
    },
    "proactive_actions": {
        "id",
        "subject_type",
        "subject_id",
        "trigger_type",
        "dedupe_key",
        "status",
        "title",
        "body",
        "payload",
        "deep_link",
        "policy_version",
        "reason",
        "scheduled_at",
        "delivered_at",
        "expires_at",
        "created_at",
        "updated_at",
    },
    "processed_events": {
        "event_id",
        "event_type",
        "processed_at",
        "outcome",
    },
}


def test_agent_metadata_only_contains_the_reduced_five_tables() -> None:
    assert set(Base.metadata.tables) == set(EXPECTED_COLUMNS)
    assert models.Conversation.__tablename__ == "conversations"


def test_table_columns_match_the_reduced_contract() -> None:
    for table_name, expected_columns in EXPECTED_COLUMNS.items():
        assert set(Base.metadata.tables[table_name].columns.keys()) == expected_columns


def test_conversation_subject_binding_check_is_registered() -> None:
    table = Base.metadata.tables["conversations"]
    checks = {
        constraint.name: str(constraint.sqltext)
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint) and constraint.name
    }
    assert "ck_conversations_subject_binding" in checks
    assert "customer_id IS NOT NULL" in checks["ck_conversations_subject_binding"]
    assert "merchant_id IS NOT NULL" in checks["ck_conversations_subject_binding"]


def test_partial_unique_indexes_are_registered() -> None:
    expected = {
        "messages": (
            "uq_messages_conversation_client_message",
            "client_message_id IS NOT NULL",
        ),
        "memory_facts": (
            "uq_memory_facts_active_subject_fact",
            "status = 'ACTIVE'",
        ),
    }
    for table_name, (index_name, predicate) in expected.items():
        indexes = {index.name: index for index in Base.metadata.tables[table_name].indexes}
        index = indexes[index_name]
        assert index.unique
        assert predicate in str(index.dialect_options["postgresql"]["where"])


def test_subject_type_checks_use_upper_snake_values() -> None:
    for table_name, check_name in (
        ("memory_facts", "ck_memory_facts_subject_type"),
        ("proactive_actions", "ck_proactive_actions_subject_type"),
    ):
        checks = {
            constraint.name: str(constraint.sqltext)
            for constraint in Base.metadata.tables[table_name].constraints
            if isinstance(constraint, CheckConstraint) and constraint.name
        }
        assert "CUSTOMER" in checks[check_name]
        assert "MERCHANT" in checks[check_name]


def test_proactive_scheduler_index_is_registered() -> None:
    indexes = {index.name for index in Base.metadata.tables["proactive_actions"].indexes}
    assert "ix_proactive_actions_status_scheduled" in indexes


def test_message_conversation_cascade_and_no_agent_run_tables() -> None:
    messages = Base.metadata.tables["messages"]
    foreign_keys = list(messages.foreign_keys)
    assert len(foreign_keys) == 1
    assert foreign_keys[0].target_fullname == "conversations.id"
    assert foreign_keys[0].ondelete == "CASCADE"

    assert "agent_runs" not in Base.metadata.tables
    assert "tool_calls" not in Base.metadata.tables
