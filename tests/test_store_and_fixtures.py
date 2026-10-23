"""Tests for TraceStore, mcp-trace schema compatibility, and demo fixtures."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from mcp_inspector_studio.fixtures import seed_demo_database
from mcp_inspector_studio.store import TraceStore


def test_seed_demo_database_and_idempotency(tmp_path: Path) -> None:
    db_path = tmp_path / "studio.db"
    first = seed_demo_database(db_path)
    assert first["seeded"] is True
    assert len(first["sessions"]) == 2

    second = seed_demo_database(db_path)
    assert second["seeded"] is False
    assert len(second["sessions"]) == 2

    reset_res = seed_demo_database(db_path, reset=True)
    assert reset_res["seeded"] is True
    assert len(reset_res["sessions"]) == 2


def test_mcp_trace_schema_compatibility(tmp_path: Path) -> None:
    db_path = tmp_path / "compat.db"
    seed_demo_database(db_path)

    conn = sqlite3.connect(str(db_path))
    sess_cols = {row[1] for row in conn.execute("PRAGMA table_info(sessions)").fetchall()}
    ev_cols = {row[1] for row in conn.execute("PRAGMA table_info(events)").fetchall()}
    conn.close()

    assert {"id", "command_json", "started_at", "ended_at", "exit_code"}.issubset(sess_cols)
    assert {
        "id",
        "session_id",
        "seq",
        "rpc_id",
        "method",
        "target",
        "request_json",
        "response_json",
        "request_bytes",
        "response_bytes",
        "estimated_tokens",
        "latency_ms",
        "offset_ms",
        "is_error",
        "error_code",
        "error_message",
        "created_at",
    }.issubset(ev_cols)


def test_filters_and_execution_graph(tmp_path: Path) -> None:
    db_path = tmp_path / "graph.db"
    seed_demo_database(db_path)

    with TraceStore(db_path) as store:
        all_events = store.list_events("demo-incident-triage")
        assert len(all_events) == 8

        tool_events = store.list_events("demo-incident-triage", method="tools/call")
        assert len(tool_events) == 5

        err_events = store.list_events("demo-incident-triage", errors_only=True)
        assert len(err_events) == 1
        assert err_events[0]["target"] == "db_query"

        graph = store.get_session_graph("demo-incident-triage")
        assert len(graph["nodes"]) == 8
        assert any(e["kind"] == "retry" for e in graph["edges"])
        assert any(n["status"] == "error" and n["lane"] == 1 for n in graph["nodes"])
