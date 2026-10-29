# Security Policy — mcp-inspector-studio

## What needs protecting

`mcp-inspector-studio` is a local-first web UI and REST API (`ThreadingHTTPServer`) for inspecting AI agent / MCP execution graphs, token/latency waterfalls in SQLite, and replaying recorded tool calls.

- **Assets at risk:** Recorded MCP payloads in SQLite (potentially containing user prompts, file contents, or tool secrets), local host execution during `replay.py`, and browser UI integrity.
- **Threat actors & vectors:** Stored XSS from untrusted MCP tool outputs rendered in the web UI; command injection via replay target configuration; CSRF/DNS rebinding triggering unintended tool replays; SQL injection in `store.py`.

## Security controls

| Control | How it works | Framework mapping |
|---|---|---|
| Parameterized SQLite queries (`store.py`) | All trace queries and inserts use parameterized SQL. | OWASP A03 (SQL Injection) |
| Safe subprocess replay (`replay.py`) | Executes replay targets without `shell=True`. | OWASP A03 (Command Injection) |
| Defensive HTTP headers & escaped UI rendering (`server.py`) | Enforces CSP / `X-Content-Type-Options` and escapes untrusted trace payloads in the browser UI. | OWASP A03 (XSS), A05 |
| Zero external runtime dependencies | Python 3.11+ standard library only. | OWASP A06, SLSA |
| CI/CD & supply-chain hardening | SHA-pinned GitHub Actions, `permissions: {}` default-deny, `persist-credentials: false`, CodeQL (`security-extended`), and Dependabot 7-day cooldown. | SLSA, OWASP A05 / A06 |

## Secrets & credentials handling

Trace databases may contain sensitive data returned by MCP tools. Restrict access to the SQLite file and bind the web server to `127.0.0.1`.

## Known limits

- No built-in authentication; do not expose the HTTP server to untrusted networks.
- Replaying recorded `tools/call` steps can trigger side effects on target MCP servers.
- Trace payloads are not automatically redacted or encrypted at rest.

## Reporting a vulnerability

Please report security vulnerabilities privately via GitHub Security Advisories rather than opening a public issue:

- **Private advisory:** https://github.com/Kaathihan/mcp-inspector-studio/security/advisories/new
