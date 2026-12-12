"""The server over the MCP protocol: in process, and as the subprocess Claude Code or Claude Desktop would start
(`python -m mcp_server` over stdio, from another working directory, with PYTHONPATH pointing here)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import anyio
from mcp.client import Client
from mcp.client.stdio import StdioServerParameters

from mcp_server.server import mcp

ROOT = Path(__file__).resolve().parents[1]
TOOLS = {"list_metrics", "describe_metric", "query_metric", "list_tables", "run_sql"}


def payload(result) -> dict:
    return json.loads(result.content[0].text)


def test_tools_are_listed_and_annotated_read_only() -> None:
    async def run() -> None:
        async with Client(mcp) as client:
            listed = (await client.list_tools()).tools
            assert {t.name for t in listed} == TOOLS
            for tool in listed:
                assert tool.description, tool.name
                assert tool.annotations.read_only_hint is True
                assert tool.annotations.destructive_hint is False

    anyio.run(run)


def test_a_metric_question_and_a_refusal_over_the_protocol() -> None:
    async def run() -> None:
        async with Client(mcp) as client:
            answer = await client.call_tool("query_metric", {
                "metrics": ["net_revenue"], "start_date": "2026-10-01", "end_date": "2026-10-31"})
            assert not answer.is_error
            body = payload(answer)
            assert body["provenance"]["as_of_date"] == "2026-10-31"
            assert body["provenance"]["relations"] == ["marts.fct_order_lines"]
            refused = await client.call_tool("run_sql", {"sql": "drop table marts.dim_channel"})
            assert refused.is_error
            assert "only SELECT" in refused.content[0].text

    anyio.run(run)


def test_the_stdio_server_starts_the_way_a_client_starts_it(tmp_path: Path) -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_server"],
        cwd=tmp_path,
        env={"PYTHONPATH": str(ROOT)},
    )

    async def run() -> None:
        async with Client(params) as client:
            assert {t.name for t in (await client.list_tools()).tools} == TOOLS
            body = payload(await client.call_tool("list_metrics", {}))
            assert "net_revenue" in {m["name"] for m in body["metrics"]}

    anyio.run(run)
