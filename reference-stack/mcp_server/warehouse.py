"""Read-only access to the DuckDB build, shared by every tool of the MCP server.

Three layers keep a query from changing anything or reading outside the published layers:

1. `check_select` parses the statement with sqlglot: exactly one statement, a query (SELECT, WITH, UNION), no
   INTO, no table functions, and every relation schema-qualified in an allowed schema (marts, gold).
2. `connect` opens the file read-only, with file system access disabled and the configuration locked, so a
   statement the parser let through still cannot write, attach a database, install an extension or read a file.
3. `run_select` caps the rows it returns and interrupts a query that runs past the timeout.

A connection lives only for one call, so the server holds no lock between calls and `dbt build` can run while an
agent is connected.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb
import sqlglot
from mcp.server.mcpserver.exceptions import ToolError
from sqlglot import exp

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get("REFERENCE_STACK_DB", ROOT / "dbt" / "reference_stack.duckdb"))
TARGET_DIR = Path(os.environ.get("REFERENCE_STACK_TARGET", ROOT / "dbt" / "target"))
CATALOG = DB_PATH.stem
ALLOWED_SCHEMAS = ("marts", "gold")
DEFAULT_ROW_CAP = 200
MAX_ROW_CAP = 1000
TIMEOUT_SECONDS = float(os.environ.get("REFERENCE_STACK_QUERY_TIMEOUT", "10"))

_FORBIDDEN_NODES = (exp.Into, exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Alter, exp.Command,
                    exp.Copy, exp.Pragma, exp.Set, exp.Merge, exp.TruncateTable, exp.Describe)


class RefusedError(ToolError, ValueError):
    """A request the server refuses on purpose; the agent sees the message, which says what to do instead."""


def connect() -> duckdb.DuckDBPyConnection:
    if not DB_PATH.exists():
        raise RefusedError(f"no build at {DB_PATH}; run `dbt build --profiles-dir .` in reference-stack/dbt first")
    return duckdb.connect(
        str(DB_PATH),
        read_only=True,
        config={"enable_external_access": False, "lock_configuration": True, "threads": 2, "memory_limit": "1GB"},
    )


def check_select(sql: str) -> list[str]:
    """Return the relations a single read-only query reads, or raise RefusedError saying why it is refused."""
    try:
        statements = [s for s in sqlglot.parse(sql, dialect="duckdb") if s is not None]
    except sqlglot.errors.ParseError as err:
        raise RefusedError(f"the statement does not parse as DuckDB SQL: {str(err).splitlines()[0]}") from err
    if len(statements) != 1:
        raise RefusedError(f"send exactly one statement; got {len(statements)}")
    tree = statements[0]
    if not isinstance(tree, exp.Query):
        raise RefusedError(f"only SELECT queries are allowed; got {tree.key.upper()}")
    for node in tree.walk():
        if isinstance(node, _FORBIDDEN_NODES):
            raise RefusedError(f"only SELECT queries are allowed; found {node.key.upper()}")
    cte_names = {cte.alias_or_name for cte in tree.find_all(exp.CTE)}
    relations = set()
    for table in tree.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            raise RefusedError("table functions are not allowed; read the published tables (see list_tables)")
        if not table.db:
            if table.name in cte_names:
                continue
            raise RefusedError(f"qualify `{table.name}` with its schema, e.g. marts.{table.name} (see list_tables)")
        if table.catalog and table.catalog != CATALOG:
            raise RefusedError(f"only the {CATALOG} database is readable")
        if table.db not in ALLOWED_SCHEMAS:
            raise RefusedError(
                f"schema `{table.db}` is not published to agents; read {' or '.join(ALLOWED_SCHEMAS)} (see list_tables)"
            )
        relations.add(f"{table.db}.{table.name}")
    return sorted(relations)


def to_json_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dt.datetime):
        return value.date().isoformat() if value.time() == dt.time(0) else value.isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    return value


def execute(sql: str, max_rows: int) -> tuple[list[str], list[dict[str, Any]], bool]:
    """Run SQL on a fresh read-only connection with a timeout; return columns, up to max_rows rows, truncated."""
    con = connect()
    timer = threading.Timer(TIMEOUT_SECONDS, con.interrupt)
    timer.start()
    try:
        cursor = con.execute(sql)
        columns = [d[0] for d in cursor.description]
        fetched = cursor.fetchmany(max_rows + 1)
    except duckdb.InterruptException as err:
        raise RefusedError(f"the query ran longer than {TIMEOUT_SECONDS:g} s and was stopped") from err
    except duckdb.Error as err:
        raise RefusedError(f"DuckDB refused the query: {str(err).splitlines()[0]}") from err
    finally:
        timer.cancel()
        con.close()
    rows = [{c: to_json_value(v) for c, v in zip(columns, row)} for row in fetched[:max_rows]]
    return columns, rows, len(fetched) > max_rows


def run_select(sql: str, max_rows: int = DEFAULT_ROW_CAP) -> dict[str, Any]:
    if not 1 <= max_rows <= MAX_ROW_CAP:
        raise RefusedError(f"max_rows must be between 1 and {MAX_ROW_CAP}")
    relations = check_select(sql)
    columns, rows, truncated = execute(sql, max_rows)
    return {"columns": columns, "rows": rows, "row_count": len(rows), "truncated": truncated,
            "relations": relations}


# ---- build metadata -------------------------------------------------------------------------------------------

_manifest_cache: dict[str, Any] = {"mtime": None, "data": None}


def manifest() -> dict[str, Any]:
    """dbt's manifest.json, reloaded when a new build or parse rewrites it."""
    path = TARGET_DIR / "manifest.json"
    if not path.exists():
        raise RefusedError(f"no dbt manifest at {path}; run `dbt build --profiles-dir .` in reference-stack/dbt")
    mtime = path.stat().st_mtime
    if _manifest_cache["mtime"] != mtime:
        _manifest_cache["data"] = json.loads(path.read_text(encoding="utf8"))
        _manifest_cache["mtime"] = mtime
    return _manifest_cache["data"]


def as_of_date() -> str:
    """The day the build describes: the as_of_date Gold carries (the seeds end on it)."""
    _, rows, _ = execute("select max(as_of_date) as as_of_date from gold.gld_inventory_needs", 1)
    return rows[0]["as_of_date"]


def build_info() -> dict[str, Any]:
    meta = manifest()["metadata"]
    return {
        "as_of_date": as_of_date(),
        "database": f"{DB_PATH.name} (DuckDB, opened read-only)",
        "dbt_version": meta.get("dbt_version"),
        "dbt_invocation_id": meta.get("invocation_id"),
        "built_at": meta.get("generated_at"),
    }


def published_tables() -> list[dict[str, Any]]:
    """The models agents may read with run_sql, with their descriptions and column types, from the manifest."""
    tables = []
    for node in manifest()["nodes"].values():
        if node["resource_type"] != "model" or node["schema"] not in ALLOWED_SCHEMAS:
            continue
        tables.append({
            "table": f"{node['schema']}.{node['alias'] or node['name']}",
            "description": " ".join(node.get("description", "").split()),
            "columns": [
                {"name": c["name"], "type": c.get("data_type"), "description": c.get("description", "")}
                for c in node.get("columns", {}).values()
            ],
        })
    return sorted(tables, key=lambda t: (t["table"].split(".")[0] != "marts", t["table"]))
