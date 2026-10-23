"""SQLite trace store compatible with mcp-trace schemas, plus replay history."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    command_json TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    exit_code INTEGER
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    rpc_id TEXT,
    method TEXT NOT NULL,
    target TEXT,
    request_json TEXT,
    response_json TEXT,
    request_bytes INTEGER NOT NULL DEFAULT 0,
    response_bytes INTEGER NOT NULL DEFAULT 0,
    estimated_tokens INTEGER NOT NULL DEFAULT 0,
    latency_ms REAL NOT NULL DEFAULT 0.0,
    offset_ms REAL NOT NULL DEFAULT 0.0,
    is_error INTEGER NOT NULL DEFAULT 0,
    error_code INTEGER,
    error_message TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_events_session_seq ON events(session_id, seq);

CREATE TABLE IF NOT EXISTS replay_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER NOT NULL,
    session_id TEXT NOT NULL,
    server_command_json TEXT NOT NULL,
    edited_params_json TEXT,
    replayed_response_json TEXT,
    matched INTEGER NOT NULL DEFAULT 0,
    latency_ms REAL NOT NULL DEFAULT 0.0,
    error TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_replays_event_id ON replay_runs(event_id);
"""


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def estimate_tokens(num_bytes: int) -> int:
    """Estimate LLM token count from UTF-8 byte length (~4 bytes per token)."""
    if num_bytes <= 0:
        return 0
    return max(1, (num_bytes + 3) // 4)


def safe_json_loads(raw: str | None) -> Any:
    """Parse JSON safely, returning None on empty or invalid input."""
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def extract_target(method: str, params: Any) -> str | None:
    """Extract logical target (tool name or resource URI) from JSON-RPC params."""
    if not isinstance(params, dict):
        return None
    if method == "tools/call":
        name = params.get("name")
        return str(name) if name is not None else None
    if method == "resources/read":
        uri = params.get("uri")
        return str(uri) if uri is not None else None
    return None


class TraceStore:
    """Thread-safe SQLite store for MCP trace sessions, events, and replay runs."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        if self.db_path.parent and str(self.db_path.parent) != ".":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
            self._conn.executescript(_SCHEMA_SQL)
            self._conn.commit()

    def __enter__(self) -> TraceStore:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        with self._lock:
            self._conn.close()

    def create_session(
        self,
        command: list[str],
        session_id: str | None = None,
        started_at: str | None = None,
    ) -> str:
        """Create and persist a new session, returning its session_id."""
        sid = session_id or uuid.uuid4().hex[:12]
        ts = started_at or utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO sessions (id, command_json, started_at)
                VALUES (?, ?, ?)
                """,
                (sid, json.dumps(list(command)), ts),
            )
            self._conn.commit()
        return sid

    def finish_session(
        self,
        session_id: str,
        exit_code: int | None,
        ended_at: str | None = None,
    ) -> None:
        """Mark a session as completed with exit code and end timestamp."""
        ts = ended_at or utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                UPDATE sessions
                SET ended_at = ?, exit_code = ?
                WHERE id = ?
                """,
                (ts, exit_code, session_id),
            )
            self._conn.commit()

    def add_event(
        self,
        *,
        session_id: str,
        seq: int,
        method: str,
        rpc_id: str | None = None,
        target: str | None = None,
        request_obj: Any = None,
        response_obj: Any = None,
        latency_ms: float = 0.0,
        offset_ms: float = 0.0,
        is_error: bool = False,
        error_code: int | None = None,
        error_message: str | None = None,
        created_at: str | None = None,
    ) -> int:
        """Insert a trace event and return its auto-incremented row id."""
        req_json = json.dumps(request_obj) if request_obj is not None else None
        resp_json = json.dumps(response_obj) if response_obj is not None else None
        req_bytes = len(req_json.encode("utf-8")) if req_json else 0
        resp_bytes = len(resp_json.encode("utf-8")) if resp_json else 0
        tokens = estimate_tokens(req_bytes + resp_bytes)
        ts = created_at or utc_now_iso()
        if target is None and isinstance(request_obj, dict):
            target = extract_target(method, request_obj.get("params"))

        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO events (
                    session_id, seq, rpc_id, method, target,
                    request_json, response_json,
                    request_bytes, response_bytes, estimated_tokens,
                    latency_ms, offset_ms,
                    is_error, error_code, error_message, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    seq,
                    rpc_id,
                    method,
                    target,
                    req_json,
                    resp_json,
                    req_bytes,
                    resp_bytes,
                    tokens,
                    round(latency_ms, 3),
                    round(offset_ms, 3),
                    1 if is_error else 0,
                    error_code,
                    error_message,
                    ts,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def clear_all(self) -> None:
        """Delete all sessions, events, and replay runs."""
        with self._lock:
            self._conn.execute("DELETE FROM replay_runs;")
            self._conn.execute("DELETE FROM events;")
            self._conn.execute("DELETE FROM sessions;")
            self._conn.commit()

    def list_sessions(self) -> list[dict[str, Any]]:
        """Return all sessions ordered by most recent, enriched with summary metrics."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT
                    s.id,
                    s.command_json,
                    s.started_at,
                    s.ended_at,
                    s.exit_code,
                    COUNT(e.id) AS event_count,
                    SUM(CASE WHEN e.method = 'tools/call' THEN 1 ELSE 0 END) AS tool_call_count,
                    SUM(CASE WHEN e.method = 'resources/read' THEN 1 ELSE 0 END) AS resource_read_count,
                    SUM(CASE WHEN e.is_error = 1 THEN 1 ELSE 0 END) AS error_count,
                    COALESCE(SUM(e.estimated_tokens), 0) AS total_tokens,
                    COALESCE(SUM(e.latency_ms), 0.0) AS total_latency_ms,
                    COALESCE(MAX(e.offset_ms + e.latency_ms), 0.0) AS duration_ms
                FROM sessions s
                LEFT JOIN events e ON e.session_id = s.id
                GROUP BY s.id
                ORDER BY s.started_at DESC, s.id ASC
                """
            ).fetchall()

        return [self._session_row_to_dict(row) for row in rows]

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        """Return a single session with summary metrics, or None if not found."""
        with self._lock:
            row = self._conn.execute(
                """
                SELECT
                    s.id,
                    s.command_json,
                    s.started_at,
                    s.ended_at,
                    s.exit_code,
                    COUNT(e.id) AS event_count,
                    SUM(CASE WHEN e.method = 'tools/call' THEN 1 ELSE 0 END) AS tool_call_count,
                    SUM(CASE WHEN e.method = 'resources/read' THEN 1 ELSE 0 END) AS resource_read_count,
                    SUM(CASE WHEN e.is_error = 1 THEN 1 ELSE 0 END) AS error_count,
                    COALESCE(SUM(e.estimated_tokens), 0) AS total_tokens,
                    COALESCE(SUM(e.latency_ms), 0.0) AS total_latency_ms,
                    COALESCE(MAX(e.offset_ms + e.latency_ms), 0.0) AS duration_ms
                FROM sessions s
                LEFT JOIN events e ON e.session_id = s.id
                WHERE s.id = ?
                GROUP BY s.id
                """,
                (session_id,),
            ).fetchone()
        if row is None:
            return None
        return self._session_row_to_dict(row)

    def list_events(
        self,
        session_id: str,
        method: str | None = None,
        errors_only: bool = False,
    ) -> list[dict[str, Any]]:
        """Return ordered trace events for a session with optional filters."""
        clauses = ["session_id = ?"]
        params: list[Any] = [session_id]
        if method:
            clauses.append("method = ?")
            params.append(method)
        if errors_only:
            clauses.append("is_error = 1")
        where_sql = " AND ".join(clauses)

        with self._lock:
            rows = self._conn.execute(
                f"""
                SELECT *
                FROM events
                WHERE {where_sql}
                ORDER BY seq ASC, id ASC
                """,
                params,
            ).fetchall()
        return [self._event_row_to_dict(row) for row in rows]

    def get_event(self, event_id: int) -> dict[str, Any] | None:
        """Return a single trace event by primary key id."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM events WHERE id = ?",
                (event_id,),
            ).fetchone()
        if row is None:
            return None
        return self._event_row_to_dict(row)

    def get_session_graph(self, session_id: str) -> dict[str, Any]:
        """Build an execution graph (nodes + edges) for a session's events."""
        events = self.list_events(session_id)
        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []

        if not events:
            return {"nodes": nodes, "edges": edges}

        prev_main_id: str | None = None
        prev_event: dict[str, Any] | None = None

        for idx, ev in enumerate(events):
            node_id = f"ev-{ev['id']}"
            is_error = bool(ev["is_error"])
            method = ev["method"]

            if method in ("initialize", "notifications/initialized"):
                kind = "init"
            elif method == "tools/call":
                kind = "tool"
            elif method == "resources/read":
                kind = "resource"
            else:
                kind = "meta"

            # Place error recovery / fallback calls on a branch lane for visual clarity
            lane = 0
            edge_kind = "next"
            source_id = prev_main_id

            if prev_event is not None and prev_event["is_error"]:
                if ev["target"] and ev["target"] == prev_event["target"]:
                    lane = 1
                    edge_kind = "retry"
                    source_id = f"ev-{prev_event['id']}"
                else:
                    edge_kind = "recover"
                    source_id = f"ev-{prev_event['id']}"
            elif is_error:
                lane = 1

            label = ev["target"] or method
            nodes.append(
                {
                    "id": node_id,
                    "event_id": ev["id"],
                    "seq": ev["seq"],
                    "method": method,
                    "target": ev["target"],
                    "label": label,
                    "kind": kind,
                    "status": "error" if is_error else "ok",
                    "latency_ms": ev["latency_ms"],
                    "estimated_tokens": ev["estimated_tokens"],
                    "depth": idx,
                    "lane": lane,
                }
            )

            if source_id is not None:
                edges.append(
                    {
                        "id": f"e-{source_id}-{node_id}",
                        "source": source_id,
                        "target": node_id,
                        "kind": edge_kind,
                    }
                )

            if lane == 0 or not is_error:
                prev_main_id = node_id
            elif prev_main_id is None:
                prev_main_id = node_id
            prev_event = ev

        return {"nodes": nodes, "edges": edges}

    def record_replay(
        self,
        *,
        event_id: int,
        session_id: str,
        server_command: list[str],
        edited_params: Any,
        replayed_response: Any,
        matched: bool,
        latency_ms: float,
        error: str | None = None,
    ) -> int:
        """Persist a replay run result and return its row id."""
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO replay_runs (
                    event_id, session_id, server_command_json,
                    edited_params_json, replayed_response_json,
                    matched, latency_ms, error, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    session_id,
                    json.dumps(list(server_command)),
                    json.dumps(edited_params) if edited_params is not None else None,
                    json.dumps(replayed_response) if replayed_response is not None else None,
                    1 if matched else 0,
                    round(latency_ms, 3),
                    error,
                    utc_now_iso(),
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def list_replays(self, event_id: int) -> list[dict[str, Any]]:
        """Return replay history for a specific event, newest first."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT *
                FROM replay_runs
                WHERE event_id = ?
                ORDER BY id DESC
                LIMIT 20
                """,
                (event_id,),
            ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            results.append(
                {
                    "id": row["id"],
                    "event_id": row["event_id"],
                    "session_id": row["session_id"],
                    "server_command": safe_json_loads(row["server_command_json"]) or [],
                    "edited_params": safe_json_loads(row["edited_params_json"]),
                    "replayed_response": safe_json_loads(row["replayed_response_json"]),
                    "matched": bool(row["matched"]),
                    "latency_ms": float(row["latency_ms"]),
                    "error": row["error"],
                    "created_at": row["created_at"],
                }
            )
        return results

    @staticmethod
    def _session_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "command": safe_json_loads(row["command_json"]) or [],
            "started_at": row["started_at"],
            "ended_at": row["ended_at"],
            "exit_code": row["exit_code"],
            "event_count": int(row["event_count"] or 0),
            "tool_call_count": int(row["tool_call_count"] or 0),
            "resource_read_count": int(row["resource_read_count"] or 0),
            "error_count": int(row["error_count"] or 0),
            "total_tokens": int(row["total_tokens"] or 0),
            "total_latency_ms": round(float(row["total_latency_ms"] or 0.0), 2),
            "duration_ms": round(float(row["duration_ms"] or 0.0), 2),
        }

    @staticmethod
    def _event_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        request_obj = safe_json_loads(row["request_json"])
        response_obj = safe_json_loads(row["response_json"])
        return {
            "id": row["id"],
            "session_id": row["session_id"],
            "seq": int(row["seq"]),
            "rpc_id": row["rpc_id"],
            "method": row["method"],
            "target": row["target"],
            "request": request_obj,
            "response": response_obj,
            "request_bytes": int(row["request_bytes"]),
            "response_bytes": int(row["response_bytes"]),
            "estimated_tokens": int(row["estimated_tokens"]),
            "latency_ms": round(float(row["latency_ms"]), 2),
            "offset_ms": round(float(row["offset_ms"]), 2),
            "is_error": bool(row["is_error"]),
            "error_code": row["error_code"],
            "error_message": row["error_message"],
            "created_at": row["created_at"],
        }
