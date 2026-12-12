"""The tools the MCP server exposes, as plain functions (the evaluation suite calls them directly).

Every answer carries a `provenance` block: the metric definitions or the relations read, the as_of_date of the
build, the dbt invocation that produced it, and for metric queries the SQL MetricFlow compiled. The docstrings are
what the agent reads to choose a tool, so they say when to use each one.
"""
from __future__ import annotations

from typing import Any, Optional

from . import warehouse
from .semantic import DEFAULT_LIMIT, SemanticLayer

_semantic = SemanticLayer()


def list_metrics() -> dict[str, Any]:
    """List the governed business metrics (name, label, type, description).

    Start here for any question about revenue, profit, margin, orders, units, customers, cancellations or stock:
    a metric has one definition, so two agents asking the same question get the same number.
    """
    return {"metrics": _semantic.list_metrics(), "provenance": warehouse.build_info()}


def describe_metric(name: str) -> dict[str, Any]:
    """Explain one metric: its definition, the models it reads, and every dimension and time grain it can be grouped
    or filtered by. Call it before query_metric to pick valid group_by and filter names.
    """
    return {**_semantic.describe(name), "provenance": warehouse.build_info()}


def query_metric(
    metrics: list[str],
    group_by: Optional[list[str]] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    filters: Optional[dict[str, Any]] = None,
    order_by: Optional[list[str]] = None,
    limit: int = DEFAULT_LIMIT,
) -> dict[str, Any]:
    """Query governed metrics through the dbt Semantic Layer (MetricFlow compiles the SQL; you never write it).

    - metrics: one or more names from list_metrics, e.g. ["net_revenue", "orders"].
    - group_by: dimension names from describe_metric, e.g. ["channel__channel_code"], and/or a time grain:
      metric_time__day, metric_time__week, metric_time__month, metric_time__quarter, metric_time__year.
    - start_date / end_date: inclusive dates as YYYY-MM-DD, applied to the metric's time (order day, or snapshot day
      for stock metrics). Omit both for all history.
    - filters: equality on dimensions, e.g. {"channel__channel_code": "FBA"} or {"product__category": ["Recovery"]}.
    - order_by: metric or group-by names, prefix "-" for descending; defaults to the group-bys.
    Stock metrics (units_on_hand, units_on_order) are not additive over time: over a range they return the last day.
    The compiled SQL runs under the same limits as run_sql: killed after 10 seconds, at most `limit` rows (default
    500, at most 1000) and 1 MB of JSON rows; `truncated` says when rows were cut.
    """
    result = _semantic.query(
        metrics=metrics,
        group_by=group_by or [],
        start_date=start_date,
        end_date=end_date,
        filters=filters,
        order_by=order_by or [],
        limit=limit,
    )
    provenance = {
        **warehouse.build_info(),
        "metrics": result.pop("metrics"),
        "relations": result.pop("relations"),
        "compiled_by": result.pop("compiled_by"),
        "sql": result.pop("sql"),
    }
    return {**result, "provenance": provenance}


def list_tables() -> dict[str, Any]:
    """List the published tables an agent may read with run_sql (the marts star schema and Gold), with column types
    and descriptions. Only these schemas are readable: marts and gold.
    """
    return {"tables": warehouse.published_tables(), "provenance": warehouse.build_info()}


def run_sql(sql: str, max_rows: int = warehouse.DEFAULT_ROW_CAP) -> dict[str, Any]:
    """Run one read-only SELECT on the published tables, for questions no metric answers (a list of SKUs, a lookup).

    Prefer query_metric for any number that has a metric. Rules: a single SELECT (WITH, UNION and subqueries are
    fine); tables schema-qualified as marts.<table> or gold.<table>, or a CTE visible where it is used; no table
    functions, no SHOW/DESCRIBE/SUMMARIZE, no functions that read settings, variables, secrets or the catalog.
    The query runs in a separate process that is killed after 10 seconds; the answer stops at max_rows (default
    200, at most 1000) or at 1 MB of JSON rows, whichever comes first (`truncated`), and strings or lists longer
    than 2,000 items are cut (`strings_truncated`). The database is opened read-only with file access disabled.
    """
    result = warehouse.run_select(sql, max_rows=max_rows)
    provenance = {**warehouse.build_info(), "relations": result.pop("relations")}
    return {**result, "provenance": provenance}
