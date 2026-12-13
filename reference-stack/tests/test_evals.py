"""Every case in evals/questions.yml, run through the MCP server's tool functions and checked against its expected
answer. The expected SQL reads Silver, Bronze or Gold on its own connection, never through the server."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import sqlglot
import yaml
from sqlglot import exp

from mcp_server import tools, warehouse

CASES = yaml.safe_load((Path(__file__).resolve().parents[1] / "evals" / "questions.yml").read_text(encoding="utf8"))
CASES = CASES["cases"]
TOOLS = {
    "list_metrics": tools.list_metrics,
    "describe_metric": tools.describe_metric,
    "query_metric": tools.query_metric,
    "list_tables": tools.list_tables,
    "run_sql": tools.run_sql,
}


def expected_rows(sql: str) -> tuple[list[str], list[dict[str, Any]]]:
    con = warehouse.connect()
    try:
        cursor = con.execute(sql)
        columns = [d[0] for d in cursor.description]
        rows = [{c: warehouse.to_json_value(v) for c, v in zip(columns, row)} for row in cursor.fetchall()]
    finally:
        con.close()
    return columns, rows


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def assert_rows_match(actual: list[dict], expected: list[dict], columns: list[str], ordered: bool, tol: float):
    assert len(actual) == len(expected), f"{len(actual)} rows, expected {len(expected)}: {actual} vs {expected}"
    if not ordered:
        def key(row: dict) -> tuple:
            return tuple(str(row[c]) for c in columns if not is_number(row[c]))
        actual, expected = sorted(actual, key=key), sorted(expected, key=key)
    for got, want in zip(actual, expected):
        for column in columns:
            g, w = got[column], want[column]
            if is_number(w) and is_number(g):
                assert abs(g - w) <= tol, f"{column}: got {g}, expected {w} (tolerance {tol})"
            else:
                assert g == w, f"{column}: got {g!r}, expected {w!r}"


def test_the_set_is_a_real_evaluation() -> None:
    ids = [c["id"] for c in CASES]
    assert len(ids) == len(set(ids)), "case ids must be unique"
    assert 15 <= len(CASES) <= 30


@pytest.mark.parametrize("case", [c for c in CASES if "sql" in c["expected"]],
                         ids=[c["id"] for c in CASES if "sql" in c["expected"]])
def test_expected_answers_never_read_the_marts(case: dict) -> None:
    """The expected SQL must not read what the semantic layer reads, or a wrong mart would pass on both sides."""
    tree = sqlglot.parse_one(case["expected"]["sql"], dialect="duckdb")
    schemas = {t.db.lower() for t in tree.find_all(exp.Table) if t.db}
    assert schemas, "the expected SQL must read schema-qualified tables"
    assert schemas <= {"bronze", "silver", "gold"}, f"expected SQL reads {sorted(schemas)}"


def test_some_answers_are_recomputed_from_bronze() -> None:
    def schemas(sql: str) -> set:
        return {t.db for t in sqlglot.parse_one(sql, dialect="duckdb").find_all(exp.Table) if t.db}

    from_bronze = [c["id"] for c in CASES if "sql" in c["expected"] and schemas(c["expected"]["sql"]) == {"bronze"}]
    assert len(from_bronze) >= 3, from_bronze


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_case(case: dict) -> None:
    call, expected = case["call"], case["expected"]
    tool = TOOLS[call["tool"]]

    if "refused" in expected:
        with pytest.raises(warehouse.RefusedError) as refusal:
            tool(**call["arguments"])
        assert expected["refused"] in str(refusal.value)
        return

    answer = tool(**call["arguments"])
    provenance = answer["provenance"]
    assert provenance["as_of_date"] == "2026-10-31"
    assert provenance["dbt_invocation_id"]

    if "dimensions_include" in expected:
        names = {d["name"] for d in answer["dimensions"]}
        assert set(expected["dimensions_include"]) <= names
        assert not set(expected["dimensions_exclude"]) & names
        return

    columns, want = expected_rows(expected["sql"])
    assert set(answer["columns"]) == set(columns)
    assert_rows_match(answer["rows"], want, columns, expected.get("ordered", False), expected.get("tolerance", 0.005))
    assert all(r.split(".")[0] in warehouse.ALLOWED_SCHEMAS for r in provenance["relations"])
    if call["tool"] == "query_metric":
        assert [m["name"] for m in provenance["metrics"]] == call["arguments"]["metrics"]
        assert provenance["sql"].lstrip().upper().startswith(("SELECT", "WITH", "--"))
