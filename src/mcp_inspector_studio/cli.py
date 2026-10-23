"""Command-line interface for MCP Inspector Studio."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from mcp_inspector_studio import __version__
from mcp_inspector_studio.fixtures import seed_demo_database
from mcp_inspector_studio.replay import run_mock_mcp_server
from mcp_inspector_studio.server import create_server


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mcp-inspector-studio",
        description="Local-first web UI & replay studio for MCP execution traces.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser(
        "init-demo",
        help="Initialize a SQLite trace database with realistic demo MCP sessions.",
    )
    p_init.add_argument(
        "--db",
        default="studio.db",
        help="Path to SQLite trace database (default: studio.db)",
    )
    p_init.add_argument(
        "--reset",
        action="store_true",
        help="Clear existing sessions and re-seed demo data.",
    )

    p_serve = sub.add_parser(
        "serve",
        help="Start the local MCP Inspector Studio web server.",
    )
    p_serve.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host (default: 127.0.0.1)",
    )
    p_serve.add_argument(
        "--port",
        type=int,
        default=8090,
        help="Bind port (default: 8090)",
    )
    p_serve.add_argument(
        "--db",
        default="studio.db",
        help="Path to SQLite trace database (default: studio.db)",
    )

    sub.add_parser(
        "mock-server",
        help="Run the built-in deterministic stdio MCP mock server.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "init-demo":
        result = seed_demo_database(Path(args.db), reset=bool(args.reset))
        sessions = result["sessions"]
        status = "Seeded" if result["seeded"] else "Already seeded"
        print(f"{status} {len(sessions)} session(s) in {result['db_path']}")
        return 0

    if args.command == "serve":
        db_path = Path(args.db)
        server = create_server(db_path, host=args.host, port=args.port)
        actual_host, actual_port = server.server_address[:2]
        print(
            f"MCP Inspector Studio listening at http://{actual_host}:{actual_port} "
            f"(db: {db_path})",
            flush=True,
        )
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down MCP Inspector Studio...", flush=True)
        finally:
            server.shutdown()
            server.server_close()
            server.store.close()
        return 0

    if args.command == "mock-server":
        return run_mock_mcp_server()

    return 1


if __name__ == "__main__":
    sys.exit(main())
