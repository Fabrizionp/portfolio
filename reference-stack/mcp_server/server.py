"""The MCP server: five read-only tools over the DuckDB build, on the stdio transport.

Connect it to Claude Code or Claude Desktop with the snippets in reference-stack/README.md. Every tool is
annotated read-only, idempotent and closed-world; the guarantees themselves live in warehouse.py.
"""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations

from . import tools

INSTRUCTIONS = """\
You are connected to the reference stack, a dbt project on DuckDB with synthetic multi-channel e-commerce data.
To answer a business question: call list_metrics, then describe_metric for the metric you need, then query_metric.
Use run_sql only when no metric answers the question, and read list_tables first. Every answer has a provenance
block; cite the as_of_date and the metric definition or the relations it read."""

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

mcp = MCPServer(name="reference-stack", version="1.5.0", instructions=INSTRUCTIONS)
for fn in (tools.list_metrics, tools.describe_metric, tools.query_metric, tools.list_tables, tools.run_sql):
    mcp.add_tool(fn, annotations=READ_ONLY)


def main() -> None:
    mcp.run()  # stdio


if __name__ == "__main__":
    main()
