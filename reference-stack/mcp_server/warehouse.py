"""Read-only access to the DuckDB build, shared by every tool of the MCP server.

Four layers keep a query from changing anything, reading outside the published layers or running away:

1. `check_select` reads the statement with two parsers that must both agree. DuckDB's own parser (the one that
   will run the query, so no tokenizer trick can hide a table from it) must see exactly one SELECT; its syntax
   tree is walked scope by scope. sqlglot reads it again with scope analysis. In both, a relation is a CTE only if
   a CTE of that name is visible where it is used; every other relation must be schema-qualified in an allowed
   schema (marts, gold). Table functions, SHOW/DESCRIBE/SUMMARIZE, INTO and functions that expose settings,
   variables, secrets or the catalog are refused.
2. The query runs in a child process (`sandbox.py`) on a connection opened read-only, with file system access
   disabled and the configuration locked: even a statement the parsers let through cannot write, attach a
   database, install an extension or read a file.
3. The parent kills the child at the deadline (10 s by default, `REFERENCE_STACK_QUERY_TIMEOUT`).
4. The answer stops at the row cap and at 1 MB of JSON rows (`REFERENCE_STACK_MAX_RESPONSE_BYTES`); strings and
   lists longer than 2,000 items are cut. Each cut is flagged in the answer.

Connections last one call, so the server holds no lock between calls and `dbt build` can run while an agent is
connected.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable

import duckdb
import sqlglot
from mcp.server.mcpserver.exceptions import ToolError
from sqlglot import exp
from sqlglot.optimizer.scope import traverse_scope

from .sandbox import CONNECTION_CONFIG, refusal_for, to_json_value

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get("REFERENCE_STACK_DB", ROOT / "dbt" / "reference_stack.duckdb"))
TARGET_DIR = Path(os.environ.get("REFERENCE_STACK_TARGET", ROOT / "dbt" / "target"))
SANDBOX = Path(__file__).resolve().with_name("sandbox.py")
CATALOG = DB_PATH.stem
ALLOWED_SCHEMAS = ("marts", "gold")
DEFAULT_ROW_CAP = 200
MAX_ROW_CAP = 1000
MAX_CELL_ITEMS = 2000
TIMEOUT_SECONDS = 10.0                      # REFERENCE_STACK_QUERY_TIMEOUT overrides it, read on every call
MAX_RESPONSE_BYTES = 1_000_000              # REFERENCE_STACK_MAX_RESPONSE_BYTES overrides it

# Functions that would tell an agent about the machine rather than the data: settings (paths), variables,
# secrets, the catalog, or that run SQL handed to them as a string.
DENIED_FUNCTIONS = {
    "current_setting", "getvariable", "getenv", "which_secret", "current_schemas", "sql_auto_complete",
    "query", "query_table", "json_serialize_sql", "json_deserialize_sql", "json_execute_serialized_sql",
    "in_search_path", "obj_description", "col_description", "shobj_description",
}
# json_serialize_plan binds any SQL string against the real catalog and folds counts and predicates into the plan.
DENIED_FUNCTION_PREFIXES = ("duckdb_", "pragma_", "pg_", "read_", "parquet_", "sqlite_", "iceberg_", "delta_",
                            "postgres_", "mysql_", "json_serialize", "json_deserialize", "json_execute")
_FORBIDDEN_NODES = (exp.Into, exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Alter, exp.Command,
                    exp.Copy, exp.Pragma, exp.Set, exp.Merge, exp.TruncateTable, exp.Describe)


class RefusedError(ToolError, ValueError):
    """A request the server refuses on purpose; the agent sees the message, which says what to do instead."""


def timeout_seconds() -> float:
    return float(os.environ.get("REFERENCE_STACK_QUERY_TIMEOUT", TIMEOUT_SECONDS))


def max_response_bytes() -> int:
    return int(os.environ.get("REFERENCE_STACK_MAX_RESPONSE_BYTES", MAX_RESPONSE_BYTES))


def connect() -> duckdb.DuckDBPyConnection:
    """An in-process read-only connection, for the server's own fixed queries (never an agent's SQL)."""
    if not DB_PATH.exists():
        raise RefusedError(f"no build at {DB_PATH}; run `dbt build --profiles-dir .` in reference-stack/dbt first")
    try:
        return duckdb.connect(str(DB_PATH), read_only=True, config=CONNECTION_CONFIG)
    except duckdb.Error as err:
        raise RefusedError(refusal_for(err, opening=True)) from err


# ---- layer 1: two parsers --------------------------------------------------------------------------------------

def _denied_function(name: str) -> bool:
    name = name.lower()
    return name in DENIED_FUNCTIONS or name.startswith(DENIED_FUNCTION_PREFIXES)


def _check_relation(catalog: str, schema: str, name: str, visible_ctes: Iterable[str]) -> str | None:
    """Return 'schema.table' for a published relation, None for a visible CTE, or raise RefusedError."""
    catalog, schema, lname = (catalog or "").lower(), (schema or "").lower(), (name or "").lower()
    if not schema and not catalog:
        if lname in visible_ctes:
            return None
        raise RefusedError(f"`{name}` is neither a published table nor a CTE visible at that point; qualify "
                           f"published tables as marts.<table> or gold.<table> (see list_tables)")
    if catalog and catalog != CATALOG:
        raise RefusedError(f"only the {CATALOG} database is readable")
    if schema not in ALLOWED_SCHEMAS:
        raise RefusedError(
            f"schema `{schema}` is not published to agents; read {' or '.join(ALLOWED_SCHEMAS)} (see list_tables)")
    return f"{schema}.{lname}"


def _walk_duckdb(node: Any, visible: frozenset, found: set) -> None:
    """Walk DuckDB's syntax tree (json_serialize_sql), tracking which CTE names are visible in each scope."""
    if isinstance(node, list):
        for item in node:
            _walk_duckdb(item, visible, found)
        return
    if not isinstance(node, dict):
        return
    cte_map = (node.get("cte_map") or {}).get("map") or []
    if cte_map:
        seen = set(visible)
        for entry in cte_map:            # a CTE body sees the CTEs defined before it, never the ones after it
            _walk_duckdb(entry.get("value"), frozenset(seen), found)
            seen.add(str(entry.get("key", "")).lower())
        visible = frozenset(seen)
    kind = node.get("type")
    if kind == "RECURSIVE_CTE_NODE":
        # DuckDB binds the anchor (left) before the recursive CTE exists, so only the recursive branch sees its name
        name = str(node.get("cte_name", "")).lower()
        for key, value in node.items():
            if key != "cte_map":
                _walk_duckdb(value, visible if key == "left" else visible | {name}, found)
        return
    if kind == "BASE_TABLE":
        relation = _check_relation(node.get("catalog_name", ""), node.get("schema_name", ""),
                                   node.get("table_name", ""), visible)
        if relation:
            found.add(relation)
    elif kind == "TABLE_FUNCTION":
        raise RefusedError("table functions are not allowed; read the published tables (see list_tables)")
    elif kind == "SHOW_REF":
        raise RefusedError("only SELECT queries are allowed; use list_tables to see tables and columns")
    if node.get("class") == "FUNCTION" and _denied_function(str(node.get("function_name", ""))):
        raise RefusedError(f"function `{node.get('function_name')}` is not available to agents")
    for key, value in node.items():
        if key != "cte_map":
            _walk_duckdb(value, visible, found)


def _duckdb_relations(sql: str) -> set:
    con = duckdb.connect(":memory:", config={"enable_external_access": False, "lock_configuration": True})
    try:
        try:
            statements = con.extract_statements(sql)
        except duckdb.Error as err:
            raise RefusedError(f"the statement does not parse as DuckDB SQL: {str(err).splitlines()[0]}") from err
        if len(statements) != 1:
            raise RefusedError(f"send exactly one statement; got {len(statements)}")
        if statements[0].type != duckdb.StatementType.SELECT:
            raise RefusedError(f"only SELECT queries are allowed; got {statements[0].type.name}")
        tree = json.loads(con.execute("select json_serialize_sql(?)", [sql]).fetchone()[0])
    finally:
        con.close()
    if tree.get("error"):
        raise RefusedError(f"only SELECT queries are allowed ({tree.get('error_message')})")
    found: set = set()
    _walk_duckdb(tree.get("statements", []), frozenset(), found)
    return found


def _sqlglot_relations(sql: str) -> set:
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
        if isinstance(node, exp.Func) and _denied_function(node.sql_name() if not isinstance(node, exp.Anonymous)
                                                            else str(node.this)):
            raise RefusedError(f"function `{node.sql_name().lower()}` is not available to agents")
    # A table node is a CTE reference only when sqlglot's scope analysis resolves it to a CTE in its own scope;
    # anything it cannot place is treated as a real relation.
    cte_references: set[int] = set()
    try:
        for scope in traverse_scope(tree):
            for _, (node, source) in scope.selected_sources.items():
                if isinstance(node, exp.Table) and not isinstance(source, exp.Table) and node.name in scope.cte_sources:
                    cte_references.add(id(node))
    except Exception:  # noqa: BLE001  (an unscopable query gets no CTE exemption at all)
        cte_references = set()
    found: set = set()
    for table in tree.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            raise RefusedError("table functions are not allowed; read the published tables (see list_tables)")
        visible = {table.name.lower()} if id(table) in cte_references else set()
        relation = _check_relation(table.catalog, table.db, table.name, visible)
        if relation:
            found.add(relation)
    return found


def check_select(sql: str) -> list[str]:
    """Return the published relations a single read-only query reads, or raise RefusedError saying why not."""
    if not isinstance(sql, str) or not sql.strip():
        raise RefusedError("send one SELECT statement")
    return sorted(_duckdb_relations(sql) | _sqlglot_relations(sql))


# ---- layers 2 to 4: the child process ----------------------------------------------------------------------------

def execute(sql: str, max_rows: int) -> dict[str, Any]:
    """Run SQL in the sandbox child: read-only, killed at the deadline, answer capped in rows and bytes."""
    if not DB_PATH.exists():
        raise RefusedError(f"no build at {DB_PATH}; run `dbt build --profiles-dir .` in reference-stack/dbt first")
    request = {"db": str(DB_PATH), "sql": sql, "max_rows": max_rows, "max_bytes": max_response_bytes(),
               "max_cell": MAX_CELL_ITEMS}
    deadline = timeout_seconds()
    try:
        child = subprocess.run(
            [sys.executable, "-I", str(SANDBOX)],
            input=json.dumps(request).encode("utf-8"),
            capture_output=True,
            timeout=deadline,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as err:
        raise RefusedError(f"the query ran longer than {deadline:g} s and was stopped") from err
    try:
        answer = json.loads(child.stdout.decode("ascii"))
    except (UnicodeDecodeError, json.JSONDecodeError) as err:
        detail = child.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or [f"exit {child.returncode}"]
        raise RefusedError(f"the query process failed: {detail[0][:300]}") from err
    if "error" in answer:
        raise RefusedError(answer["error"])
    answer["limits"] = {"max_rows": max_rows, "max_response_bytes": request["max_bytes"],
                        "max_cell_items": MAX_CELL_ITEMS, "timeout_seconds": deadline}
    return answer


def run_select(sql: str, max_rows: int = DEFAULT_ROW_CAP) -> dict[str, Any]:
    if isinstance(max_rows, bool) or not isinstance(max_rows, int) or not 1 <= max_rows <= MAX_ROW_CAP:
        raise RefusedError(f"max_rows must be a whole number between 1 and {MAX_ROW_CAP}")
    relations = check_select(sql)
    answer = execute(sql, max_rows)
    return {"columns": answer["columns"], "rows": answer["rows"], "row_count": len(answer["rows"]),
            "truncated": answer["truncated"], "strings_truncated": answer["strings_truncated"],
            "limits": answer["limits"], "relations": relations}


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
    con = connect()
    try:
        value = con.execute("select max(as_of_date) from gold.gld_inventory_needs").fetchone()[0]
    finally:
        con.close()
    return to_json_value(value)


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
                {"name": c["name"], "type": c.get("data_type"), "description": " ".join(c.get("description", "").split())}
                for c in node.get("columns", {}).values()
            ],
        })
    return sorted(tables, key=lambda t: (t["table"].split(".")[0] != "marts", t["table"]))
