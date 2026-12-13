"""The dbt Semantic Layer, compiled by MetricFlow in-process and executed on the read-only DuckDB connection.

The agent never writes the SQL behind a metric: it names metrics, group-bys, a date range and filters; MetricFlow
compiles them from the definitions in the dbt project (dbt/target/semantic_manifest.json) into DuckDB SQL, and
the server runs that SQL read-only and returns it with the rows, so every number can be traced to its definition.
"""
from __future__ import annotations

import datetime as dt
import difflib
import json
import logging
import math
import re
from importlib.metadata import version
from typing import Any, Optional, Sequence

import sqlglot
from metricflow.data_table.mf_table import MetricFlowDataTable
from metricflow.engine.metricflow_engine import MetricFlowEngine, MetricFlowQueryRequest
from metricflow.protocols.sql_client import SqlEngine
from metricflow.sql.render.duckdb_renderer import DuckDbSqlPlanRenderer
from metricflow.sql.render.sql_plan_renderer import SqlPlanRenderer
from metricflow_semantics.model.dbt_manifest_parser import parse_manifest_from_dbt_generated_manifest
from metricflow_semantics.model.semantic_manifest_lookup import SemanticManifestLookup
from metricflow_semantics.sql.sql_bind_parameters import SqlBindParameterSet
from sqlglot import exp

from . import warehouse
from .warehouse import RefusedError

logging.getLogger("metricflow").setLevel(logging.WARNING)
logging.getLogger("metricflow_semantics").setLevel(logging.WARNING)

TIME_GRAINS = ("day", "week", "month", "quarter", "year")
MAX_METRICS = 6
MAX_GROUP_BY = 4
DEFAULT_LIMIT = 500
MAX_LIMIT = 1000
MAX_FILTER_VALUES = 100
_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
_DIMENSION = re.compile(r"^[a-z][a-z0-9_]*__[a-z][a-z0-9_]*$")


class ReadOnlyDuckDbClient:
    """MetricFlow's SqlClient protocol over a read-only DuckDB connection; execute() is refused."""

    @property
    def sql_engine_type(self) -> SqlEngine:
        return SqlEngine.DUCKDB

    @property
    def sql_plan_renderer(self) -> SqlPlanRenderer:
        return DuckDbSqlPlanRenderer()

    def query(self, stmt: str, sql_bind_parameter_set: SqlBindParameterSet = SqlBindParameterSet()
              ) -> MetricFlowDataTable:
        # The server only asks MetricFlow to compile (explain); it runs the SQL itself through warehouse.execute,
        # so the deadline and the size cap apply. Nothing in MetricFlow should need to run a query here.
        raise RefusedError("MetricFlow compiles only; the server runs the compiled SQL in its sandbox")

    def execute(self, stmt: str, sql_bind_parameter_set: SqlBindParameterSet = SqlBindParameterSet()) -> None:
        raise RefusedError("the semantic layer is read-only")

    def dry_run(self, stmt: str, sql_bind_parameter_set: SqlBindParameterSet = SqlBindParameterSet()) -> None:
        con = warehouse.connect()
        try:
            con.execute(f"explain {stmt}")
        finally:
            con.close()

    def close(self) -> None:
        pass

    def render_bind_parameter_key(self, bind_parameter_key: str) -> str:
        return f"${bind_parameter_key}"


class SemanticLayer:
    """Loads the semantic manifest (again whenever dbt rewrites it) and answers metric questions."""

    def __init__(self) -> None:
        self._mtime: Optional[float] = None
        self._raw: dict[str, Any] = {}
        self._engine: Optional[MetricFlowEngine] = None

    def _load(self) -> None:
        path = warehouse.TARGET_DIR / "semantic_manifest.json"
        if not path.exists():
            raise RefusedError(f"no semantic manifest at {path}; run `dbt build --profiles-dir .` in reference-stack/dbt")
        mtime = path.stat().st_mtime
        if mtime == self._mtime:
            return
        text = path.read_text(encoding="utf8")
        self._raw = json.loads(text)
        manifest = parse_manifest_from_dbt_generated_manifest(manifest_json_string=text)
        self._engine = MetricFlowEngine(SemanticManifestLookup(manifest), ReadOnlyDuckDbClient())
        self._mtime = mtime

    @property
    def engine(self) -> MetricFlowEngine:
        self._load()
        assert self._engine is not None
        return self._engine

    def _metrics(self) -> dict[str, dict[str, Any]]:
        self._load()
        return {m["name"]: m for m in self._raw["metrics"] if not m["type_params"].get("is_private")}

    def _relation(self, semantic_model: str) -> str:
        model = next(s for s in self._raw["semantic_models"] if s["name"] == semantic_model)
        return f"{model['node_relation']['schema_name']}.{model['node_relation']['alias']}"

    def _metric(self, name: str) -> dict[str, Any]:
        metrics = self._metrics()
        if name not in metrics:
            close = difflib.get_close_matches(name, list(metrics), n=3)
            hint = f"; did you mean {', '.join(close)}?" if close else "; call list_metrics for the names"
            raise RefusedError(f"unknown metric `{name}`{hint}")
        return metrics[name]

    def definition(self, name: str) -> str:
        m = self._metric(name)
        tp = m["type_params"]
        if m["type"] == "simple":
            agg = tp["metric_aggregation_params"]
            text = f"{agg['agg']}({tp['expr']}) over {self._relation(agg['semantic_model'])}, on {agg['agg_time_dimension']}"
            if agg.get("non_additive_dimension"):
                nad = agg["non_additive_dimension"]
                text += f"; not additive over {nad['name']} (takes the {nad['window_choice']} day of the period)"
            return text
        if m["type"] == "ratio":
            return f"{tp['numerator']['name']} / {tp['denominator']['name']}"
        if m["type"] == "derived":
            return f"{tp['expr']} (inputs: {', '.join(i['name'] for i in tp['metrics'])})"
        if m["type"] == "cumulative":
            ctp = tp["cumulative_type_params"]
            window = ctp.get("window")
            span = f"a trailing {window['count']}-{window['granularity']} window" if window else "the period to date"
            return f"sum of {ctp['metric']['name']} over {span}"
        return m["type"]

    def _inputs(self, name: str) -> list[str]:
        """The simple metrics a metric is computed from, in order, without repeats."""
        m = self._metric(name)
        tp = m["type_params"]
        if m["type"] == "simple":
            return [name]
        if m["type"] == "ratio":
            children = [tp["numerator"]["name"], tp["denominator"]["name"]]
        elif m["type"] == "derived":
            children = [i["name"] for i in tp["metrics"]]
        elif m["type"] == "cumulative":
            children = [tp["cumulative_type_params"]["metric"]["name"]]
        else:
            children = []
        out: list[str] = []
        for child in children:
            out += [x for x in self._inputs(child) if x not in out]
        return out

    def source_models(self, name: str) -> list[str]:
        models = []
        for simple in self._inputs(name):
            relation = self._relation(self._metric(simple)["type_params"]["metric_aggregation_params"]["semantic_model"])
            if relation not in models:
                models.append(relation)
        return models

    def list_metrics(self) -> list[dict[str, Any]]:
        return [
            {"name": n, "label": m.get("label"), "type": m["type"], "description": m.get("description", "")}
            for n, m in sorted(self._metrics().items())
        ]

    def dimensions(self, names: Sequence[str]) -> list[dict[str, Any]]:
        dims = self.engine.list_dimensions(metric_names=list(names))
        return [
            {"name": d.dunder_name, "description": d.description or ""}
            for d in dims
            if d.type.value == "categorical" and len(d.entity_links) == 1  # multi-hop duplicates left out
        ]

    def describe(self, name: str) -> dict[str, Any]:
        m = self._metric(name)
        return {
            "name": name,
            "label": m.get("label"),
            "description": m.get("description", ""),
            "type": m["type"],
            "definition": self.definition(name),
            "computed_from": self._inputs(name),
            "source_models": self.source_models(name),
            "time_grains": [f"metric_time__{g}" for g in TIME_GRAINS],
            "dimensions": self.dimensions([name]),
        }

    def query(
        self,
        metrics: Sequence[str],
        group_by: Sequence[str] = (),
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        filters: Optional[dict[str, Any]] = None,
        order_by: Sequence[str] = (),
        limit: int = DEFAULT_LIMIT,
    ) -> dict[str, Any]:
        metrics, group_by, order_by = list(metrics), list(group_by), list(order_by)
        if not 1 <= len(metrics) <= MAX_METRICS:
            raise RefusedError(f"ask for 1 to {MAX_METRICS} metrics")
        if len(group_by) > MAX_GROUP_BY:
            raise RefusedError(f"group by at most {MAX_GROUP_BY} dimensions")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_LIMIT:
            raise RefusedError(f"limit must be between 1 and {MAX_LIMIT}")
        for name in metrics:
            self._metric(name)
        for name in group_by:
            if not (_DIMENSION.match(name) or name == "metric_time"):
                raise RefusedError(f"`{name}` is not a group-by name; describe_metric lists them")
        for item in order_by:
            if item.lstrip("-") not in metrics + group_by:
                raise RefusedError(f"order_by `{item}` must be one of the metrics or group-bys (prefix - to sort descending)")
        start = _parse_date(start_date, "start_date")
        end = _parse_date(end_date, "end_date")
        if start and end and start > end:
            raise RefusedError("start_date is after end_date")
        request = MetricFlowQueryRequest.create(
            metric_names=metrics,
            group_by_names=group_by or None,
            time_constraint_start=start,
            time_constraint_end=end,
            where_constraints=_where(filters) or None,
            order_by_names=order_by or group_by or None,
            limit=limit,
        )
        try:
            sql = self.engine.explain(request).sql_statement.sql
        except RefusedError:
            raise
        except Exception as err:  # MetricFlow explains what is wrong (unknown dimension, invalid grouping...)
            raise RefusedError(f"the semantic layer refused the query: {str(err)[:1500]}") from err
        relations = _relations(sql)
        outside = [r for r in relations if r.split(".")[0] not in warehouse.ALLOWED_SCHEMAS]
        if outside:
            raise RefusedError(f"the compiled query reads unpublished relations: {', '.join(outside)}")
        answer = warehouse.execute(sql, limit)
        return {
            "columns": answer["columns"],
            "rows": answer["rows"],
            "row_count": len(answer["rows"]),
            "truncated": answer["truncated"],
            "strings_truncated": answer["strings_truncated"],
            "limits": answer["limits"],
            "metrics": [{"name": n, "definition": self.definition(n)} for n in metrics],
            "relations": relations,
            "sql": sql,
            "compiled_by": f"MetricFlow {version('metricflow')} from dbt/target/semantic_manifest.json",
        }


def _parse_date(value: Optional[str], field: str) -> Optional[dt.datetime]:
    if value is None:
        return None
    try:
        return dt.datetime.combine(dt.date.fromisoformat(value), dt.time(0))
    except (TypeError, ValueError) as err:
        raise RefusedError(f"{field} must be a date as YYYY-MM-DD; got {value!r}") from err


def _literal(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            raise RefusedError(f"filter values must be finite numbers; got {value!r}")
        return repr(value)
    if isinstance(value, str):
        if "{" in value or "}" in value:
            raise RefusedError("filter values cannot contain { or }")  # MetricFlow renders filters with Jinja
        return "'" + value.replace("'", "''") + "'"
    raise RefusedError(f"filter values must be text, numbers or booleans; got {value!r}")


def _where(filters: Optional[dict[str, Any]]) -> list[str]:
    """Equality / IN filters on categorical dimensions, compiled to MetricFlow where clauses."""
    clauses = []
    for name, value in (filters or {}).items():
        if not _DIMENSION.match(name):
            raise RefusedError(f"filter `{name}` is not a dimension name; describe_metric lists them")
        dimension = "{{ Dimension('" + name + "') }}"
        if isinstance(value, list):
            if not 1 <= len(value) <= MAX_FILTER_VALUES:
                raise RefusedError(f"filter `{name}` takes 1 to {MAX_FILTER_VALUES} values")
            clauses.append(f"{dimension} in ({', '.join(_literal(v) for v in value)})")
        else:
            clauses.append(f"{dimension} = {_literal(value)}")
    return clauses


def _relations(sql: str) -> list[str]:
    tree = sqlglot.parse_one(sql, dialect="duckdb")
    return sorted({f"{t.db}.{t.name}" for t in tree.find_all(exp.Table) if t.db})
