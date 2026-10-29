"""Stdlib ThreadingHTTPServer backend for MCP Inspector Studio."""

from __future__ import annotations

import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from mcp_inspector_studio.fixtures import seed_demo_database
from mcp_inspector_studio.replay import replay_event
from mcp_inspector_studio.store import TraceStore

STATIC_DIR = Path(__file__).resolve().parent / "static"


class StudioHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer bound to a TraceStore instance."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        store: TraceStore,
    ) -> None:
        self.store = store
        super().__init__(server_address, StudioRequestHandler)


class StudioRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler serving static UI files and JSON REST API endpoints."""

    server: StudioHTTPServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Keep stdout clean during tests and CLI runs; override if verbose logging is needed.
        return

    def _send_security_headers(self) -> None:
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _send_static(self, filename: str) -> None:
        target = (STATIC_DIR / filename).resolve()
        if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Static asset not found"})
            return

        content_type, _ = mimetypes.guess_type(str(target))
        if not content_type:
            content_type = "application/octet-stream"
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self) -> dict[str, Any]:
        length_header = self.headers.get("Content-Length")
        if not length_header:
            return {}
        try:
            length = int(length_header)
        except ValueError as exc:
            raise ValueError("Invalid Content-Length header") from exc
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON request body: {exc}") from exc
        if not isinstance(parsed, dict):
            raise ValueError("JSON request body must be an object")
        return parsed

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            self._send_static("index.html")
            return
        if path in ("/styles.css", "/app.js"):
            self._send_static(path.lstrip("/"))
            return

        if path == "/api/health":
            sessions = self.server.store.list_sessions()
            self._send_json(
                HTTPStatus.OK,
                {
                    "status": "ok",
                    "db_path": str(self.server.store.db_path),
                    "session_count": len(sessions),
                },
            )
            return

        if path == "/api/sessions":
            sessions = self.server.store.list_sessions()
            self._send_json(HTTPStatus.OK, {"sessions": sessions})
            return

        if path.startswith("/api/sessions/"):
            session_id = unquote(path[len("/api/sessions/") :]).strip("/")
            session = self.server.store.get_session(session_id)
            if session is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Session '{session_id}' not found"})
                return
            method_filter = query.get("method", [None])[0] or None
            errors_only = query.get("errors_only", ["0"])[0] in ("1", "true", "yes")
            events = self.server.store.list_events(
                session_id,
                method=method_filter,
                errors_only=errors_only,
            )
            graph = self.server.store.get_session_graph(session_id)
            self._send_json(
                HTTPStatus.OK,
                {
                    "session": session,
                    "events": events,
                    "graph": graph,
                },
            )
            return

        if path.startswith("/api/events/"):
            raw_id = path[len("/api/events/") :].strip("/")
            try:
                event_id = int(raw_id)
            except ValueError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid event ID"})
                return
            event = self.server.store.get_event(event_id)
            if event is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Event {event_id} not found"})
                return
            replays = self.server.store.list_replays(event_id)
            self._send_json(HTTPStatus.OK, {"event": event, "replays": replays})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Not found: {path}"})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/demo/seed":
            try:
                body = self._read_json_body()
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            reset = bool(body.get("reset", False))
            result = seed_demo_database(self.server.store.db_path, reset=reset)
            self._send_json(HTTPStatus.OK, result)
            return

        if path.startswith("/api/events/") and path.endswith("/replay"):
            raw_id = path[len("/api/events/") : -len("/replay")].strip("/")
            try:
                event_id = int(raw_id)
            except ValueError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid event ID"})
                return

            try:
                body = self._read_json_body()
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            edited_params = body.get("params")
            if edited_params is not None and not isinstance(edited_params, dict):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "'params' must be a JSON object when provided"},
                )
                return

            server_command = body.get("server_command")
            if server_command is not None:
                if not isinstance(server_command, list) or not all(
                    isinstance(x, str) for x in server_command
                ):
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "'server_command' must be a list of strings"},
                    )
                    return

            use_mock = bool(body.get("use_mock", False))
            try:
                result = replay_event(
                    self.server.store,
                    event_id,
                    server_command=server_command,
                    edited_params=edited_params,
                    use_mock=use_mock,
                )
            except ValueError as exc:
                status = HTTPStatus.NOT_FOUND if "not found" in str(exc).lower() else HTTPStatus.BAD_REQUEST
                self._send_json(status, {"error": str(exc)})
                return
            except Exception as exc:  # noqa: BLE001
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})
                return

            self._send_json(HTTPStatus.OK, result)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Not found: {path}"})


def create_server(
    db_path: str | Path,
    *,
    host: str = "127.0.0.1",
    port: int = 8090,
) -> StudioHTTPServer:
    """Create and return a configured StudioHTTPServer instance."""
    store = TraceStore(db_path)
    return StudioHTTPServer((host, port), store)
