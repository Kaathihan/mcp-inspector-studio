# MCP Inspector Studio — Session & Replay Summary

Generated from live demo database (`init-demo`) via `/api/sessions` and `/api/events/<id>/replay`.

## Recorded Sessions

| Session ID | Status | Events | Errors | Total Latency (ms) | Est. Tokens |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `demo-incident-triage` | ok | 8 | 1 | 1023.1 | 800 |
| `demo-code-review` | ok | 4 | 0 | 297.1 | 359 |

## Session `demo-incident-triage` Waterfall

| ID | Method | Tool / Target | Status | Latency (ms) | Est. Tokens |
| ---: | :--- | :--- | :--- | ---: | ---: |
| 1 | `initialize` | `-` | ok | 18.4 | 87 |
| 2 | `tools/list` | `-` | ok | 11.2 | 99 |
| 3 | `resources/read` | `-` | ok | 42.6 | 97 |
| 4 | `tools/call` | `-` | ok | 128.5 | 112 |
| 5 | `tools/call` | `-` | error | 452.0 | 79 |
| 6 | `tools/call` | `-` | ok | 94.3 | 113 |
| 7 | `tools/call` | `-` | ok | 63.7 | 101 |
| 8 | `tools/call` | `-` | ok | 212.4 | 112 |

## Sample Replay (`event #4` — `tools/call`)

```json
{
  "replay_id": 1,
  "event_id": 4,
  "session_id": "demo-incident-triage",
  "method": "tools/call",
  "target": "dns_check",
  "server_command": [
    "/Users/kaathihan/.gemini/antigravity/scratch/mcp-inspector-studio/.venv/bin/python3.14",
    "-m",
    "mcp_inspector_studio.cli",
    "mock-server"
  ],
  "session_command": [
    "mcp-inspector-studio",
    "mock-server"
  ],
  "request_params": {
    "name": "dns_check",
    "arguments": {
      "domain": "api.acme-corp.example",
      "record_type": "A"
    }
  },
  "recorded_response": {
    "jsonrpc": "2.0",
    "id": "4",
    "result": {
      "content": [
        {
          "type": "text",
          "text": "{\n  \"domain\": \"api.acme-corp.example\",\n  \"record_type\": \"A\",\n  \"records\": [\n    \"198.51.100.42\",\n    \"198.51.100.43\"\n  ],\n  \"ttl\": 300,\n  \"status\": \"NOERROR\"\n}"
        }
      ],
      "isError": false
    }
  },
  "replayed_response": {
    "jsonrpc": "2.0",
    "id": "4",
    "result": {
      "content": [
        {
          "type": "text",
          "text": "{\n  \"domain\": \"api.acme-corp.example\",\n  \"record_type\": \"A\",\n  \"records\": [\n    \"198.51.100.42\",\n    \"198.51.100.43\"\n  ],\n  \"ttl\": 300,\n  \"status\": \"NOERROR\"\n}"
        }
      ],
      "isError": false
    }
  },
  "matched": true,
  "latency_ms": 84.99,
  "diff": {
    "matched": true,
    "unified_diff": [],
    "recorded_pretty": "{\n  \"id\": \"4\",\n  \"jsonrpc\": \"2.0\",\n  \"result\": {\n    \"content\": [\n      {\n        \"text\": \"{\\n  \\\"domain\\\": \\\"api.acme-corp.example\\\",\\n  \\\"record_type\\\": \\\"A\\\",\\n  \\\"records\\\": [\\n    \\\"198.51.100.42\\\",\\n    \\\"198.51.100.43\\\"\\n  ],\\n  \\\"ttl\\\": 300,\\n  \\\"status\\\": \\\"NOERROR\\\"\\n}\",\n        \"type\": \"text\"\n      }\n    ],\n    \"isError\": false\n  }\n}",
    "replayed_pretty": "{\n  \"id\": \"4\",\n  \"jsonrpc\": \"2.0\",\n  \"result\": {\n    \"content\": [\n      {\n        \"text\": \"{\\n  \\\"domain\\\": \\\"api.acme-corp.example\\\",\\n  \\\"record_type\\\": \\\"A\\\",\\n  \\\"records\\\": [\\n    \\\"198.51.100.42\\\",\\n    \\\"198.51.100.43\\\"\\n  ],\\n  \\\"ttl\\\": 300,\\n  \\\"status\\\": \\\"NOERROR\\\"\\n}\",\n        \"type\": \"text\"\n      }\n    ],\n    \"isError\": false\n  }\n}",
    "side_by_side": [
      {
        "type": "equal",
        "left_num": 1,
        "left_text": "{",
        "right_num": 1,
        "right_text": "{"
      },
      {
        "type": "equal",
        "left_num": 2,
        "left_text": "  \"id\": \"4\",",
        "right_num": 2,
        "right_text": "  \"id\": \"4\","
      },
      {
        "type": "equal",
        "left_num": 3,
        "left_text": "  \"jsonrpc\": \"2.0\",",
        "right_num": 3,
        "right_text": "  \"jsonrpc\": \"2.0\","
      },
      {
        "type": "equal",
        "left_num": 4,
        "left_text": "  \"result\": {",
        "right_num": 4,
        "right_text": "  \"result\": {"
      },
      {
        "type": "equal",
        "left_num": 5,
        "left_text": "    \"content\": [",
        "right_num": 5,
        "right_text": "    \"content\": ["
      },
      {
        "type": "equal",
        "left_num": 6,
        "left_text": "      {",
        "right_num": 6,
        "right_text": "      {"
      },
      {
        "type": "equal",
        "left_num": 7,
        "left_text": "        \"text\": \"{\\n  \\\"domain\\\": \\\"api.acme-corp.example\\\",\\n  \\\"record_type\\\": \\\"A\\\",\\n  \\\"records\\\": [\\n    \\\"198.51.100.42\\\",\\n    \\\"198.51.100.43\\\"\\n  ],\\n  \\\"ttl\\\": 300,\\n  \\\"status\\\": \\\"NOERROR\\\"\\n}\",",
        "right_num": 7,
        "right_text": "        \"text\": \"{\\n  \\\"domain\\\": \\\"api.acme-corp.example\\\",\\n  \\\"record_type\\\": \\\"A\\\",\\n  \\\"records\\\": [\\n    \\\"198.51.100.42\\\",\\n    \\\"198.51.100.43\\\"\\n  ],\\n  \\\"ttl\\\": 300,\\n  \\\"status\\\": \\\"NOERROR\\\"\\n}\","
      },
      {
        "type": "equal",
        "left_num": 8,
        "left_text": "        \"type\": \"text\"",
        "right_num": 8,
        "right_text": "        \"type\": \"text\""
      },
      {
        "type": "equal",
        "left_num": 9,
        "left_text": "      }",
        "right_num": 9,
        "right_text": "      }"
      },
      {
        "type": "equal",
        "left_num": 10,
        "left_text": "    ],",
        "right_num": 10,
        "right_text": "    ],"
      },
      {
        "type": "equal",
        "left_num": 11,
        "left_text": "    \"isError\": false",
        "right_num": 11,
        "right_text": "    \"isError\": false"
      },
      {
        "type": "equal",
        "left_num": 12,
        "left_text": "  }",
        "right_num": 12,
        "right_text": "  }"
      },
      {
        "type": "equal",
        "left_num": 13,
        "left_text": "}",
        "right_num": 13,
        "right_text": "}"
      }
    ]
  },
  "error": null
}
```
