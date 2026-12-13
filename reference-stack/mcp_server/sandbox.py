"""Run one query in a child process: the parent kills it at the deadline, and the answer has a size bound.

The parent (warehouse.execute) starts `python -I sandbox.py`, writes the request as JSON on stdin and reads the
answer as JSON on stdout. This file imports only the standard library and duckdb, so the child starts in about a
tenth of a second. Inside the child the database is opened read-only with file system access disabled and the
configuration locked; rows are fetched in small batches and the answer stops growing at `max_bytes` of JSON, with
long strings and lists cut to `max_cell` items. Every cut is flagged in the answer.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import sys
import uuid
from decimal import Decimal
from typing import Any

import duckdb

CONNECTION_CONFIG = {"enable_external_access": False, "lock_configuration": True, "threads": 2,
                     "memory_limit": "1GB"}


def to_json_value(value: Any, max_cell: int | None = None, cut: list | None = None) -> Any:
    """A DuckDB value as JSON; with max_cell, strings and lists longer than that are cut and `cut` is marked."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dt.datetime):
        return value.date().isoformat() if value.time() == dt.time(0) and value.tzinfo is None else value.isoformat()
    if isinstance(value, (dt.date, dt.time)):
        return value.isoformat()
    if isinstance(value, (dt.timedelta, uuid.UUID)):
        return str(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"<blob, {len(bytes(value))} bytes>"
    if isinstance(value, str):
        if max_cell is not None and len(value) > max_cell:
            if cut is not None:
                cut.append(True)
            return value[:max_cell]
        return value
    if isinstance(value, (list, tuple)):
        items = list(value)
        if max_cell is not None and len(items) > max_cell:
            if cut is not None:
                cut.append(True)
            items = items[:max_cell]
        return [to_json_value(v, max_cell, cut) for v in items]
    if isinstance(value, dict):
        return {str(k): to_json_value(v, max_cell, cut) for k, v in value.items()}
    if isinstance(value, float) and not math.isfinite(value):
        return None                                   # NaN and Infinity are not JSON
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return str(value)


def refusal_for(err: Exception, opening: bool = False) -> str:
    text = str(err).splitlines()[0] if str(err) else type(err).__name__
    if isinstance(err, duckdb.IOException) and (opening or "lock" in text.lower()):
        return ("the database file could not be opened; another process, usually a running dbt build, holds it. "
                f"Retry when the build ends. ({text})")
    return f"DuckDB refused the query: {text}"


def run(request: dict) -> dict:
    max_rows, max_bytes, max_cell = request["max_rows"], request["max_bytes"], request["max_cell"]
    try:
        con = duckdb.connect(request["db"], read_only=True, config=CONNECTION_CONFIG)
    except duckdb.Error as err:
        return {"error": refusal_for(err, opening=True)}
    try:
        cursor = con.execute(request["sql"])
        columns = [d[0] for d in cursor.description]
        rows: list[dict] = []
        size, truncated, cut = 2, False, []
        while not truncated:
            batch = cursor.fetchmany(256)
            if not batch:
                break
            for raw in batch:
                if len(rows) == max_rows:
                    truncated = True
                    break
                row = {c: to_json_value(v, max_cell, cut) for c, v in zip(columns, raw)}
                row_bytes = len(json.dumps(row, allow_nan=False)) + 1
                if size + row_bytes > max_bytes:
                    truncated = True
                    break
                rows.append(row)
                size += row_bytes
        return {"columns": columns, "rows": rows, "truncated": truncated, "strings_truncated": bool(cut)}
    except duckdb.Error as err:
        return {"error": refusal_for(err)}
    finally:
        con.close()


def main() -> None:
    request = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    sys.stdout.buffer.write(json.dumps(run(request), ensure_ascii=True, allow_nan=False).encode("ascii"))


if __name__ == "__main__":
    main()
