"""The guards around run_sql and query_metric: the parser layer, the DuckDB layer underneath it, the row cap and
the timeout. Each refusal must say what to do instead."""
from __future__ import annotations

import duckdb
import pytest

from mcp_server import tools, warehouse

ALLOWED = [
    "select count(*) from marts.fct_order_lines",
    "with c as (select channel_code from marts.dim_channel) select * from c",
    "select sku from marts.dim_product union all select sku from gold.gld_inventory_needs",
    "select * from reference_stack.marts.dim_channel",
    "from marts.dim_date select date_day limit 3",
]

REFUSED = {
    "select 1; select 2": "exactly one statement",
    "delete from marts.fct_orders": "only SELECT",
    "drop table gold.gld_inventory_needs": "only SELECT",
    "create table marts.x as select 1": "only SELECT",
    "insert into marts.dim_channel select * from marts.dim_channel": "only SELECT",
    "select * into marts.copy from marts.dim_channel": "only SELECT",
    "attach 'other.duckdb'": "only SELECT",
    "pragma database_list": "only SELECT",
    "set threads = 8": "only SELECT",
    "copy marts.dim_channel to 'out.csv'": "only SELECT",
    "select * from raw.orders": "not published",
    "select * from silver.slv_order_lines": "not published",
    "select * from information_schema.tables": "not published",
    "select * from other_db.marts.dim_channel": "only the reference_stack database",
    "select * from fct_orders": "qualify `fct_orders`",
    "select * from read_csv('dbt/seeds/orders.csv')": "table functions",
    "select * from read_parquet('x.parquet')": "table functions",
    "select * from glob('*')": "table functions",
    "selec * from marts.dim_channel": "does not parse",
}


@pytest.mark.parametrize("sql", ALLOWED)
def test_published_selects_pass_the_parser(sql: str) -> None:
    assert all(r.split(".")[0] in warehouse.ALLOWED_SCHEMAS for r in warehouse.check_select(sql))


@pytest.mark.parametrize("sql,reason", REFUSED.items(), ids=list(REFUSED))
def test_everything_else_is_refused_with_a_reason(sql: str, reason: str) -> None:
    with pytest.raises(warehouse.RefusedError, match=reason.replace("`", ".")):
        tools.run_sql(sql)


@pytest.mark.parametrize("sql", [
    "create table marts.x as select 1",
    "attach 'other.duckdb' as other",
    "copy (select 1) to 'out.csv'",
    "select * from read_csv('dbt/seeds/orders.csv')",
    "install httpfs",
    "set enable_external_access = true",
])
def test_the_connection_refuses_writes_and_file_access_even_without_the_parser(sql: str) -> None:
    con = warehouse.connect()
    try:
        with pytest.raises(duckdb.Error):
            con.execute(sql)
    finally:
        con.close()


def test_rows_are_capped_and_truncation_is_reported() -> None:
    answer = tools.run_sql("select order_id from marts.fct_orders order by order_id", max_rows=5)
    assert answer["row_count"] == 5 and answer["truncated"] is True
    assert answer["rows"][0] == {"order_id": "O100001"}
    with pytest.raises(warehouse.RefusedError, match="max_rows"):
        tools.run_sql("select 1 as one from marts.dim_channel", max_rows=5000)


def test_a_runaway_query_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(warehouse, "TIMEOUT_SECONDS", 0.5)
    sql = ("select count(*) from marts.fct_order_lines as a, marts.fct_order_lines as b, "
           "marts.fct_order_lines as c where a.order_id || b.order_id || c.order_id = 'no such order'")
    with pytest.raises(warehouse.RefusedError, match="longer than"):
        tools.run_sql(sql)


@pytest.mark.parametrize("arguments,reason", [
    ({"metrics": ["revenue"]}, "unknown metric"),
    ({"metrics": ["net_revenue"], "group_by": ["channel"]}, "not a group-by name"),
    ({"metrics": ["net_revenue"], "filters": {"channel__channel_code": "{{ 1 }}"}}, "cannot contain"),
    ({"metrics": ["net_revenue"], "filters": {"channel code": "FBA"}}, "not a dimension name"),
    ({"metrics": ["net_revenue"], "start_date": "October"}, "YYYY-MM-DD"),
    ({"metrics": ["net_revenue"], "start_date": "2026-10-31", "end_date": "2026-10-01"}, "after end_date"),
    ({"metrics": ["net_revenue"], "order_by": ["-units"]}, "order_by"),
    ({"metrics": ["net_revenue"], "limit": 0}, "limit"),
])
def test_query_metric_refuses_bad_arguments(arguments: dict, reason: str) -> None:
    with pytest.raises(warehouse.RefusedError, match=reason):
        tools.query_metric(**arguments)


def test_a_quote_in_a_filter_value_stays_a_value() -> None:
    answer = tools.query_metric(["net_revenue"], filters={"channel__channel_code": "FBA' or 1=1 --"})
    assert answer["rows"] == [{"net_revenue": None}]


def test_query_metric_reads_only_the_marts() -> None:
    answer = tools.query_metric(["average_order_value"], group_by=["channel__channel_code"])
    assert answer["provenance"]["relations"] == ["marts.dim_channel", "marts.fct_order_lines", "marts.fct_orders"]
    assert answer["provenance"]["metrics"] == [{"name": "average_order_value", "definition": "net_revenue / orders"}]
