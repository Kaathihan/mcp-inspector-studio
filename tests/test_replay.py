"""Tests for step replay against built-in mock and custom stdio MCP servers."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from mcp_inspector_studio.fixtures import seed_demo_database
from mcp_inspector_studio.replay import replay_event
from mcp_inspector_studio.store import TraceStore


def test_replay_unmodified_tool_call_matches_mock(tmp_path: Path) -> None:
    db_path = tmp_path / "replay.db"
    seed_demo_database(db_path)

    with TraceStore(db_path) as store:
        events = store.list_events("demo-incident-triage", method="tools/call")
        dns_ev = next(e for e in events if e["target"] == "dns_check")

        result = replay_event(store, dns_ev["id"], use_mock=True)
        assert result["matched"] is True
        assert result["error"] is None
        assert result["diff"]["matched"] is True

        history = store.list_replays(dns_ev["id"])
        assert len(history) == 1
        assert history[0]["matched"] is True


def test_replay_with_edited_params_produces_diff(tmp_path: Path) -> None:
    db_path = tmp_path / "replay_diff.db"
    seed_demo_database(db_path)

    with TraceStore(db_path) as store:
        events = store.list_events("demo-incident-triage", method="tools/call")
        rb_ev = next(e for e in events if e["target"] == "runbook_execute")

        edited = {
            "name": "runbook_execute",
            "arguments": {
                "runbook": "clear-stale-locks",
                "dry_run": False,
                "target": "prod-ro-backup",
            },
        }
        result = replay_event(store, rb_ev["id"], edited_params=edited, use_mock=True)
        assert result["matched"] is False
        assert result["error"] is None
        assert len(result["diff"]["unified_diff"]) > 0
        assert any(row["type"] != "equal" for row in result["diff"]["side_by_side"])


def test_replay_against_custom_dummy_stdio_server(tmp_path: Path) -> None:
    db_path = tmp_path / "custom_srv.db"
    seed_demo_database(db_path)

    dummy_script = tmp_path / "dummy_mcp.py"
    dummy_script.write_text(
        """
import json, sys
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    msg = json.loads(line)
    rid = msg.get("id")
    if rid is None:
        continue
    method = msg.get("method")
    if method == "initialize":
        res = {"protocolVersion": "2024-11-05", "capabilities": {}}
    elif method == "tools/call":
        res = {"content": [{"type": "text", "text": json.dumps({"custom": True, "params": msg.get("params")})}]}
    else:
        res = {}
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": rid, "result": res}) + "\\n")
    sys.stdout.flush()
""".strip(),
        encoding="utf-8",
    )

    with TraceStore(db_path) as store:
        events = store.list_events("demo-incident-triage", method="tools/call")
        dns_ev = next(e for e in events if e["target"] == "dns_check")

        result = replay_event(
            store,
            dns_ev["id"],
            server_command=[sys.executable, str(dummy_script)],
            edited_params={"domain": "custom.internal", "record_type": "TXT"},
        )
        assert result["error"] is None
        assert result["matched"] is False
        text = result["replayed_response"]["result"]["content"][0]["text"]
        parsed = json.loads(text)
        assert parsed["custom"] is True
        assert parsed["params"]["arguments"]["domain"] == "custom.internal"


def test_replay_rejects_non_replayable_event(tmp_path: Path) -> None:
    db_path = tmp_path / "bad_replay.db"
    seed_demo_database(db_path)

    with TraceStore(db_path) as store:
        init_ev = store.list_events("demo-incident-triage", method="initialize")[0]
        with pytest.raises(ValueError, match="not replayable"):
            replay_event(store, init_ev["id"], use_mock=True)
