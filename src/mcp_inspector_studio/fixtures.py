"""Demo trace fixtures compatible with mcp-trace SQLite schema."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp_inspector_studio.store import TraceStore


def _tool_result(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
        "isError": False,
    }


def seed_demo_database(db_path: str | Path, *, reset: bool = False) -> dict[str, Any]:
    """Seed realistic MCP trace sessions into the SQLite database."""
    with TraceStore(db_path) as store:
        if reset:
            store.clear_all()
        else:
            existing = {s["id"] for s in store.list_sessions()}
            if "demo-incident-triage" in existing and "demo-code-review" in existing:
                return {
                    "db_path": str(db_path),
                    "seeded": False,
                    "sessions": store.list_sessions(),
                }

        # Session 1: Incident Triage & Runbook Execution (with an error + fallback branch)
        s1 = store.create_session(
            command=["mcp-inspector-studio", "mock-server"],
            session_id="demo-incident-triage",
            started_at="2026-12-01T10:15:00+00:00",
        )

        s1_events: list[dict[str, Any]] = [
            {
                "seq": 1,
                "rpc_id": "1",
                "method": "initialize",
                "latency_ms": 18.4,
                "offset_ms": 0.0,
                "request": {
                    "jsonrpc": "2.0",
                    "id": "1",
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2024-11-05",
                        "clientInfo": {"name": "triage-agent", "version": "1.2.0"},
                    },
                },
                "response": {
                    "jsonrpc": "2.0",
                    "id": "1",
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "serverInfo": {"name": "mcp-inspector-mock", "version": "0.1.0"},
                        "capabilities": {"tools": {}, "resources": {}},
                    },
                },
            },
            {
                "seq": 2,
                "rpc_id": "2",
                "method": "tools/list",
                "latency_ms": 11.2,
                "offset_ms": 22.0,
                "request": {"jsonrpc": "2.0", "id": "2", "method": "tools/list", "params": {}},
                "response": {
                    "jsonrpc": "2.0",
                    "id": "2",
                    "result": {
                        "tools": [
                            {"name": "dns_check", "description": "Query DNS records"},
                            {"name": "db_query", "description": "Run read-only SQL diagnostics"},
                            {"name": "service_health", "description": "Check service SLO metrics"},
                            {"name": "runbook_execute", "description": "Execute or dry-run a runbook"},
                        ]
                    },
                },
            },
            {
                "seq": 3,
                "rpc_id": "3",
                "method": "resources/read",
                "target": "incident://INC-4021/summary",
                "latency_ms": 42.6,
                "offset_ms": 40.0,
                "request": {
                    "jsonrpc": "2.0",
                    "id": "3",
                    "method": "resources/read",
                    "params": {"uri": "incident://INC-4021/summary"},
                },
                "response": {
                    "jsonrpc": "2.0",
                    "id": "3",
                    "result": {
                        "contents": [
                            {
                                "uri": "incident://INC-4021/summary",
                                "mimeType": "application/json",
                                "text": json.dumps(
                                    {
                                        "incident_id": "INC-4021",
                                        "severity": "SEV-2",
                                        "service": "checkout-api",
                                        "symptom": "Elevated p99 latency in us-east-1",
                                    }
                                ),
                            }
                        ]
                    },
                },
            },
            {
                "seq": 4,
                "rpc_id": "4",
                "method": "tools/call",
                "target": "dns_check",
                "latency_ms": 128.5,
                "offset_ms": 95.0,
                "request": {
                    "jsonrpc": "2.0",
                    "id": "4",
                    "method": "tools/call",
                    "params": {
                        "name": "dns_check",
                        "arguments": {"domain": "api.acme-corp.example", "record_type": "A"},
                    },
                },
                "response": {
                    "jsonrpc": "2.0",
                    "id": "4",
                    "result": _tool_result(
                        {
                            "domain": "api.acme-corp.example",
                            "record_type": "A",
                            "records": ["198.51.100.42", "198.51.100.43"],
                            "ttl": 300,
                            "status": "NOERROR",
                        }
                    ),
                },
            },
            {
                "seq": 5,
                "rpc_id": "5",
                "method": "tools/call",
                "target": "db_query",
                "latency_ms": 452.0,
                "offset_ms": 240.0,
                "is_error": True,
                "error_code": -32001,
                "error_message": "Connection timeout to prod-ro replica after 450ms",
                "request": {
                    "jsonrpc": "2.0",
                    "id": "5",
                    "method": "tools/call",
                    "params": {
                        "name": "db_query",
                        "arguments": {
                            "env": "prod-ro",
                            "sql": "SELECT count(*) AS active_locks FROM pg_locks WHERE wait_ms > 5000",
                        },
                    },
                },
                "response": {
                    "jsonrpc": "2.0",
                    "id": "5",
                    "error": {
                        "code": -32001,
                        "message": "Connection timeout to prod-ro replica after 450ms",
                    },
                },
            },
            {
                "seq": 6,
                "rpc_id": "6",
                "method": "tools/call",
                "target": "db_query",
                "latency_ms": 94.3,
                "offset_ms": 710.0,
                "request": {
                    "jsonrpc": "2.0",
                    "id": "6",
                    "method": "tools/call",
                    "params": {
                        "name": "db_query",
                        "arguments": {
                            "env": "prod-ro-backup",
                            "sql": "SELECT count(*) AS active_locks FROM pg_locks WHERE wait_ms > 5000",
                        },
                    },
                },
                "response": {
                    "jsonrpc": "2.0",
                    "id": "6",
                    "result": _tool_result(
                        {
                            "env": "prod-ro-backup",
                            "rows": [{"active_locks": 3, "max_wait_ms": 1840}],
                            "row_count": 1,
                        }
                    ),
                },
            },
            {
                "seq": 7,
                "rpc_id": "7",
                "method": "tools/call",
                "target": "service_health",
                "latency_ms": 63.7,
                "offset_ms": 820.0,
                "request": {
                    "jsonrpc": "2.0",
                    "id": "7",
                    "method": "tools/call",
                    "params": {
                        "name": "service_health",
                        "arguments": {"service": "checkout-api", "region": "us-east-1"},
                    },
                },
                "response": {
                    "jsonrpc": "2.0",
                    "id": "7",
                    "result": _tool_result(
                        {
                            "service": "checkout-api",
                            "region": "us-east-1",
                            "status": "degraded",
                            "p99_ms": 612,
                            "error_rate_pct": 1.8,
                        }
                    ),
                },
            },
            {
                "seq": 8,
                "rpc_id": "8",
                "method": "tools/call",
                "target": "runbook_execute",
                "latency_ms": 212.4,
                "offset_ms": 900.0,
                "request": {
                    "jsonrpc": "2.0",
                    "id": "8",
                    "method": "tools/call",
                    "params": {
                        "name": "runbook_execute",
                        "arguments": {
                            "runbook": "clear-stale-locks",
                            "dry_run": True,
                            "target": "prod-ro-backup",
                        },
                    },
                },
                "response": {
                    "jsonrpc": "2.0",
                    "id": "8",
                    "result": _tool_result(
                        {
                            "runbook": "clear-stale-locks",
                            "dry_run": True,
                            "target": "prod-ro-backup",
                            "actions_planned": 2,
                            "status": "simulated_ok",
                        }
                    ),
                },
            },
        ]

        for ev in s1_events:
            store.add_event(
                session_id=s1,
                seq=ev["seq"],
                rpc_id=ev["rpc_id"],
                method=ev["method"],
                target=ev.get("target"),
                request_obj=ev["request"],
                response_obj=ev["response"],
                latency_ms=ev["latency_ms"],
                offset_ms=ev["offset_ms"],
                is_error=ev.get("is_error", False),
                error_code=ev.get("error_code"),
                error_message=ev.get("error_message"),
            )
        store.finish_session(s1, exit_code=0, ended_at="2026-12-01T10:15:01.200000+00:00")

        # Session 2: Repository Security & Drift Audit
        s2 = store.create_session(
            command=["mcp-inspector-studio", "mock-server"],
            session_id="demo-code-review",
            started_at="2026-12-01T09:42:10+00:00",
        )
        s2_events: list[dict[str, Any]] = [
            {
                "seq": 1,
                "rpc_id": "1",
                "method": "initialize",
                "latency_ms": 14.2,
                "offset_ms": 0.0,
                "request": {
                    "jsonrpc": "2.0",
                    "id": "1",
                    "method": "initialize",
                    "params": {"protocolVersion": "2024-11-05"},
                },
                "response": {
                    "jsonrpc": "2.0",
                    "id": "1",
                    "result": {"protocolVersion": "2024-11-05"},
                },
            },
            {
                "seq": 2,
                "rpc_id": "2",
                "method": "tools/call",
                "target": "git_diff_summary",
                "latency_ms": 58.0,
                "offset_ms": 20.0,
                "request": {
                    "jsonrpc": "2.0",
                    "id": "2",
                    "method": "tools/call",
                    "params": {
                        "name": "git_diff_summary",
                        "arguments": {"base": "main", "head": "feat/auth-hardening"},
                    },
                },
                "response": {
                    "jsonrpc": "2.0",
                    "id": "2",
                    "result": _tool_result(
                        {
                            "tool": "git_diff_summary",
                            "echo_arguments": {"base": "main", "head": "feat/auth-hardening"},
                            "mock_status": "ok",
                        }
                    ),
                },
            },
            {
                "seq": 3,
                "rpc_id": "3",
                "method": "tools/call",
                "target": "scan_secrets",
                "latency_ms": 145.8,
                "offset_ms": 85.0,
                "request": {
                    "jsonrpc": "2.0",
                    "id": "3",
                    "method": "tools/call",
                    "params": {
                        "name": "scan_secrets",
                        "arguments": {"paths": ["src/", "infra/"], "strict": True},
                    },
                },
                "response": {
                    "jsonrpc": "2.0",
                    "id": "3",
                    "result": _tool_result(
                        {
                            "tool": "scan_secrets",
                            "echo_arguments": {"paths": ["src/", "infra/"], "strict": True},
                            "mock_status": "ok",
                        }
                    ),
                },
            },
            {
                "seq": 4,
                "rpc_id": "4",
                "method": "tools/call",
                "target": "policy_evaluate",
                "latency_ms": 79.1,
                "offset_ms": 240.0,
                "request": {
                    "jsonrpc": "2.0",
                    "id": "4",
                    "method": "tools/call",
                    "params": {
                        "name": "policy_evaluate",
                        "arguments": {"policy": "cis-v8-ig1", "fail_on_warn": False},
                    },
                },
                "response": {
                    "jsonrpc": "2.0",
                    "id": "4",
                    "result": _tool_result(
                        {
                            "tool": "policy_evaluate",
                            "echo_arguments": {"policy": "cis-v8-ig1", "fail_on_warn": False},
                            "mock_status": "ok",
                        }
                    ),
                },
            },
        ]

        for ev in s2_events:
            store.add_event(
                session_id=s2,
                seq=ev["seq"],
                rpc_id=ev["rpc_id"],
                method=ev["method"],
                target=ev.get("target"),
                request_obj=ev["request"],
                response_obj=ev["response"],
                latency_ms=ev["latency_ms"],
                offset_ms=ev["offset_ms"],
            )
        store.finish_session(s2, exit_code=0, ended_at="2026-12-01T09:42:10.350000+00:00")

        return {
            "db_path": str(db_path),
            "seeded": True,
            "sessions": store.list_sessions(),
        }
