"""Tests for HTTP server endpoints, static assets, and CLI commands."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

from mcp_inspector_studio.cli import main as cli_main
from mcp_inspector_studio.fixtures import seed_demo_database
from mcp_inspector_studio.server import create_server


def _http_json(url: str, method: str = "GET", payload: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def test_cli_init_demo(tmp_path: Path) -> None:
    db_path = tmp_path / "cli_demo.db"
    rc = cli_main(["init-demo", "--db", str(db_path)])
    assert rc == 0
    assert db_path.is_file()


def test_http_api_and_static_assets(tmp_path: Path) -> None:
    db_path = tmp_path / "http.db"
    seed_demo_database(db_path)

    server = create_server(db_path, host="127.0.0.1", port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"

    try:
        # Static files
        for asset in ("/", "/styles.css", "/app.js"):
            with urllib.request.urlopen(f"{base}{asset}", timeout=5) as resp:
                assert resp.status == 200
                assert len(resp.read()) > 100

        # Health & sessions
        status, health = _http_json(f"{base}/api/health")
        assert status == 200
        assert health["status"] == "ok"
        assert health["session_count"] == 2

        status, sessions_res = _http_json(f"{base}/api/sessions")
        assert status == 200
        assert len(sessions_res["sessions"]) == 2

        # Session detail & graph
        status, detail = _http_json(f"{base}/api/sessions/demo-incident-triage")
        assert status == 200
        assert len(detail["events"]) == 8
        assert len(detail["graph"]["nodes"]) == 8

        # Filtered session detail
        status, errs = _http_json(f"{base}/api/sessions/demo-incident-triage?errors_only=1")
        assert status == 200
        assert len(errs["events"]) == 1

        # Event detail + POST replay
        tool_ev = next(e for e in detail["events"] if e["target"] == "service_health")
        status, ev_res = _http_json(f"{base}/api/events/{tool_ev['id']}")
        assert status == 200
        assert ev_res["event"]["target"] == "service_health"

        status, replay_res = _http_json(
            f"{base}/api/events/{tool_ev['id']}/replay",
            method="POST",
            payload={"use_mock": True},
        )
        assert status == 200
        assert replay_res["matched"] is True

        # 404 check
        status, missing = _http_json(f"{base}/api/sessions/does-not-exist")
        assert status == 404
        assert "not found" in missing["error"].lower()
    finally:
        server.shutdown()
        server.server_close()
        server.store.close()


def test_security_headers(tmp_path: Path) -> None:
    db_path = tmp_path / "headers.db"
    seed_demo_database(db_path)

    server = create_server(db_path, host="127.0.0.1", port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    expected_csp = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
    )

    try:
        for path in ("/", "/api/health"):
            with urllib.request.urlopen(f"{base}{path}", timeout=5) as resp:
                headers = {k.lower(): v for k, v in resp.headers.items()}
                assert headers.get("content-security-policy") == expected_csp
                assert headers.get("x-content-type-options") == "nosniff"
                assert headers.get("x-frame-options") == "DENY"
                assert headers.get("referrer-policy") == "no-referrer"
    finally:
        server.shutdown()
        server.server_close()
        server.store.close()
