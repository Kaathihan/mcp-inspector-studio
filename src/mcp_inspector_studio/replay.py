"""Stdio MCP client, step replay engine, JSON diff builder, and built-in mock server."""

from __future__ import annotations

import difflib
import json
import subprocess
import sys
import time
from typing import Any

from mcp_inspector_studio.store import TraceStore


def mock_server_command() -> list[str]:
    """Return the command list to launch the built-in stdio mock MCP server."""
    return [sys.executable, "-m", "mcp_inspector_studio.cli", "mock-server"]


def build_json_diff(recorded_obj: Any, replayed_obj: Any) -> dict[str, Any]:
    """Compute unified and side-by-side line diffs between two JSON objects."""
    rec_pretty = json.dumps(recorded_obj, indent=2, sort_keys=True) if recorded_obj is not None else "null"
    rep_pretty = json.dumps(replayed_obj, indent=2, sort_keys=True) if replayed_obj is not None else "null"

    rec_lines = rec_pretty.splitlines()
    rep_lines = rep_pretty.splitlines()

    unified = list(
        difflib.unified_diff(
            rec_lines,
            rep_lines,
            fromfile="recorded.json",
            tofile="replayed.json",
            lineterm="",
        )
    )

    matcher = difflib.SequenceMatcher(None, rec_lines, rep_lines)
    side_by_side: list[dict[str, Any]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                side_by_side.append(
                    {
                        "type": "equal",
                        "left_num": i1 + offset + 1,
                        "left_text": rec_lines[i1 + offset],
                        "right_num": j1 + offset + 1,
                        "right_text": rep_lines[j1 + offset],
                    }
                )
        else:
            max_len = max(i2 - i1, j2 - j1)
            for offset in range(max_len):
                left_idx = i1 + offset if offset < (i2 - i1) else None
                right_idx = j1 + offset if offset < (j2 - j1) else None
                side_by_side.append(
                    {
                        "type": tag,
                        "left_num": left_idx + 1 if left_idx is not None else None,
                        "left_text": rec_lines[left_idx] if left_idx is not None else "",
                        "right_num": right_idx + 1 if right_idx is not None else None,
                        "right_text": rep_lines[right_idx] if right_idx is not None else "",
                    }
                )

    return {
        "matched": recorded_obj == replayed_obj,
        "unified_diff": unified,
        "recorded_pretty": rec_pretty,
        "replayed_pretty": rep_pretty,
        "side_by_side": side_by_side,
    }


class StdioMcpClient:
    """Minimal JSON-RPC 2.0 stdio client for replaying MCP requests."""

    def __init__(self, command: list[str], timeout_s: float = 10.0) -> None:
        if not command:
            raise ValueError("Server command must not be empty.")
        self.command = list(command)
        self.timeout_s = timeout_s
        self._proc: subprocess.Popen[str] | None = None
        self._next_id = 1

    def __enter__(self) -> StdioMcpClient:
        self._proc = subprocess.Popen(
            self.command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        self.initialize()
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.close()

    def close(self) -> None:
        """Terminate the child MCP server process cleanly."""
        if self._proc is None:
            return
        try:
            if self._proc.stdin:
                self._proc.stdin.close()
        except OSError:
            pass
        if self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None

    def initialize(self) -> dict[str, Any]:
        """Perform standard MCP initialize + notifications/initialized handshake."""
        resp = self.request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "mcp-inspector-studio", "version": "0.1.0"},
            },
        )
        self.notify("notifications/initialized", {})
        return resp

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        """Send a JSON-RPC 2.0 notification (no response expected)."""
        if self._proc is None or self._proc.stdin is None:
            raise RuntimeError("StdioMcpClient is not running.")
        payload: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        self._proc.stdin.write(json.dumps(payload) + "\n")
        self._proc.stdin.flush()

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Send a JSON-RPC 2.0 request and wait for its matching response."""
        if self._proc is None or self._proc.stdin is None or self._proc.stdout is None:
            raise RuntimeError("StdioMcpClient is not running.")

        req_id = f"replay-{self._next_id}"
        self._next_id += 1
        payload: dict[str, Any] = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
        }
        if params is not None:
            payload["params"] = params

        self._proc.stdin.write(json.dumps(payload) + "\n")
        self._proc.stdin.flush()

        deadline = time.monotonic() + self.timeout_s
        while time.monotonic() < deadline:
            line = self._proc.stdout.readline()
            if line == "":
                stderr_out = ""
                if self._proc.stderr is not None:
                    stderr_out = self._proc.stderr.read().strip()
                raise RuntimeError(
                    f"MCP server exited before responding to {method}: {stderr_out or 'EOF'}"
                )
            stripped = line.strip()
            if not stripped:
                continue
            try:
                msg = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            if str(msg.get("id")) == req_id:
                return msg
        raise TimeoutError(f"Timed out after {self.timeout_s}s waiting for {method}")


def replay_event(
    store: TraceStore,
    event_id: int,
    *,
    server_command: list[str] | None = None,
    edited_params: dict[str, Any] | None = None,
    use_mock: bool = False,
    timeout_s: float = 10.0,
) -> dict[str, Any]:
    """Replay a recorded trace event against a live or mock stdio MCP server."""
    event = store.get_event(event_id)
    if event is None:
        raise ValueError(f"Event {event_id} not found.")

    session = store.get_session(event["session_id"])
    method = event["method"]
    if method not in ("tools/call", "resources/read", "tools/list", "resources/list"):
        raise ValueError(f"Method '{method}' is not replayable.")

    recorded_req = event.get("request") or {}
    original_params = recorded_req.get("params") if isinstance(recorded_req, dict) else {}
    if not isinstance(original_params, dict):
        original_params = {}

    if edited_params is not None:
        if method == "tools/call" and "name" not in edited_params and "name" in original_params:
            final_params = {"name": original_params["name"], "arguments": edited_params}
        else:
            final_params = edited_params
    else:
        final_params = original_params

    if use_mock or not server_command:
        cmd = mock_server_command()
    else:
        cmd = list(server_command)

    recorded_resp = event.get("response")
    replayed_resp: dict[str, Any] | None = None
    error_text: str | None = None

    t0 = time.perf_counter()
    try:
        with StdioMcpClient(cmd, timeout_s=timeout_s) as client:
            raw_resp = client.request(method, final_params)
            # Normalize rpc id to match recorded response for cleaner diffing
            if isinstance(recorded_resp, dict) and "id" in recorded_resp and isinstance(raw_resp, dict):
                replayed_resp = dict(raw_resp)
                replayed_resp["id"] = recorded_resp["id"]
            else:
                replayed_resp = raw_resp
    except Exception as exc:  # noqa: BLE001
        error_text = str(exc)

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    diff = build_json_diff(recorded_resp, replayed_resp)
    matched = bool(diff["matched"]) and error_text is None

    replay_id = store.record_replay(
        event_id=event_id,
        session_id=event["session_id"],
        server_command=cmd,
        edited_params=final_params,
        replayed_response=replayed_resp,
        matched=matched,
        latency_ms=latency_ms,
        error=error_text,
    )

    return {
        "replay_id": replay_id,
        "event_id": event_id,
        "session_id": event["session_id"],
        "method": method,
        "target": event.get("target"),
        "server_command": cmd,
        "session_command": session["command"] if session else [],
        "request_params": final_params,
        "recorded_response": recorded_resp,
        "replayed_response": replayed_resp,
        "matched": matched,
        "latency_ms": latency_ms,
        "diff": diff,
        "error": error_text,
    }


def _mock_tool_response(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Generate deterministic mock MCP tool responses for demo and offline replay."""
    if name == "dns_check":
        domain = arguments.get("domain", "example.com")
        rtype = arguments.get("record_type", "A")
        payload = {
            "domain": domain,
            "record_type": rtype,
            "records": ["198.51.100.42", "198.51.100.43"] if rtype == "A" else ["v=spf1 -all"],
            "ttl": 300,
            "status": "NOERROR",
        }
    elif name == "db_query":
        env = arguments.get("env", "prod-ro")
        if env == "prod-ro":
            return {
                "error": {
                    "code": -32001,
                    "message": "Connection timeout to prod-ro replica after 450ms",
                }
            }
        payload = {
            "env": env,
            "rows": [{"active_locks": 3, "max_wait_ms": 1840}],
            "row_count": 1,
        }
    elif name == "service_health":
        payload = {
            "service": arguments.get("service", "checkout-api"),
            "region": arguments.get("region", "us-east-1"),
            "status": "degraded",
            "p99_ms": 612,
            "error_rate_pct": 1.8,
        }
    elif name == "runbook_execute":
        payload = {
            "runbook": arguments.get("runbook", "clear-stale-locks"),
            "dry_run": bool(arguments.get("dry_run", True)),
            "target": arguments.get("target", "prod-ro-backup"),
            "actions_planned": 2,
            "status": "simulated_ok" if arguments.get("dry_run", True) else "executed",
        }
    else:
        payload = {
            "tool": name,
            "echo_arguments": arguments,
            "mock_status": "ok",
        }

    return {
        "result": {
            "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
            "isError": False,
        }
    }


def run_mock_mcp_server() -> int:
    """Run a deterministic stdio JSON-RPC 2.0 MCP server for local replay and testing."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue

        method = msg.get("method")
        rpc_id = msg.get("id")
        params = msg.get("params") or {}

        if rpc_id is None:
            # Notification (e.g. notifications/initialized) — no response
            continue

        if method == "initialize":
            body: dict[str, Any] = {
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "mcp-inspector-mock", "version": "0.1.0"},
                    "capabilities": {"tools": {}, "resources": {}},
                }
            }
        elif method == "tools/list":
            body = {
                "result": {
                    "tools": [
                        {"name": "dns_check", "description": "Query DNS records"},
                        {"name": "db_query", "description": "Run read-only SQL diagnostics"},
                        {"name": "service_health", "description": "Check service SLO metrics"},
                        {"name": "runbook_execute", "description": "Execute or dry-run a runbook"},
                    ]
                }
            }
        elif method == "tools/call":
            tool_name = str(params.get("name", "unknown"))
            tool_args = params.get("arguments")
            if not isinstance(tool_args, dict):
                tool_args = {}
            body = _mock_tool_response(tool_name, tool_args)
        elif method == "resources/read":
            uri = str(params.get("uri", ""))
            body = {
                "result": {
                    "contents": [
                        {
                            "uri": uri,
                            "mimeType": "application/json",
                            "text": json.dumps({"uri": uri, "status": "ok", "source": "mock"}),
                        }
                    ]
                }
            }
        else:
            body = {
                "error": {
                    "code": -32601,
                    "message": f"Method not found: {method}",
                }
            }

        response = {"jsonrpc": "2.0", "id": rpc_id, **body}
        sys.stdout.write(json.dumps(response) + "\n")
        sys.stdout.flush()
    return 0
