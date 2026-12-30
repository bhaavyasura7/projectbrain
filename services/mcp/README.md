# ProjectBrain Read-Only MCP Server (B33)

Read-only Model Context Protocol server over stdio (`JSON-RPC 2.0`).

- Gated behind `PB_ENABLE_MCP=1` and explicit `PB_MCP_USER_ID`.
- Exposes only read-only tools: `list_projects`, `get_project_digest`, `get_calendar_ics`, `search_project_memory`.
- Enforces project membership isolation and `Observer` redaction; exposes zero mutation or secret tools.
