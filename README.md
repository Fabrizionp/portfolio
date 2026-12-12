# Fabrizio Pescarmona · Analytics Engineer · Data Engineer

[![checks](https://github.com/Fabrizionp/portfolio/actions/workflows/checks.yml/badge.svg)](https://github.com/Fabrizionp/portfolio/actions/workflows/checks.yml)
[![reference-stack](https://github.com/Fabrizionp/portfolio/actions/workflows/reference-stack.yml/badge.svg)](https://github.com/Fabrizionp/portfolio/actions/workflows/reference-stack.yml)

## In 30 seconds

**Analytics engineer (SQL · dbt · Snowflake)** building production data platforms for US e-commerce and retail
clients since 2024, remote from São Paulo with overlap on US business hours. I write the SQL and dbt from ingestion
to tested Gold tables, and build the BI and AI products people use on top of them, so companies make better
decisions with their data.

- **Looking for:** a remote Analytics Engineer or Data Engineer role with a US or Canadian team, full-time or a
  long-term USD contract.
- **Experience:** Founder and lead analytics engineer, 360BI (Aug 2025 to present, US clients) · Data Specialist,
  Trinity BI, US remote (Sep 2024 to Sep 2025) · Market Intelligence Specialist, ICL South America (2023 to 2024) ·
  Management intern, Siemens Healthineers (2021 to 2022). Also founder of Laboris AI, a legal-tech startup (2026,
  [below](#beyond-analytics-engineering)).
- **Results:**
  - Restored about $133k of missing product cost across 50,000+ sales lines of a US retailer, with two fixes
    shipped behind flags and a logged backfill, so Power BI stopped overstating gross margin ([CS-04](case-studies/04-lakehouse-every-15-minutes.md)).
  - Took the Airbyte load that was 74% of the same retailer's Snowflake compute (678 credits a month) off the
    warehouse by landing change data as Iceberg; Power BI reads data at most 15 minutes old ([CS-04](case-studies/04-lakehouse-every-15-minutes.md)).
  - Five copies of a purchasing model became one tested dbt engine; removing double-counted demand cut the
    central-warehouse purchase recommendation from 16,681 to 13,720 units ([CS-01](case-studies/01-multi-client-dbt-dagster-platform.md), [CS-02](case-studies/02-producer-consumer-contract.md)).
  - 20+ Power BI dashboards for 200+ users at ICL, with manual work down 60% ([CS-07](case-studies/07-self-service-bi-and-design-process.md)).
- **Stack:** SQL · dbt · Snowflake · Redshift · Dagster · Python · Fivetran · Airbyte · AWS (S3, ECS, Lambda) ·
  Iceberg · GitHub Actions · Power BI · Streamlit · Postgres/Supabase · Claude Code · MCP

> **In the browser, no clone needed:** [fabrizionp.github.io/portfolio](https://fabrizionp.github.io/portfolio/)
> (dashboard demos and the dbt docs with lineage)
>
> [LinkedIn](https://www.linkedin.com/in/fabrizio-pescarmona-2680711b7/) · fabrizionpcontato@gmail.com ·
> São Paulo, Brazil · open to remote roles with US and Canadian teams

---

## What a job posting asks, and where to see it here

| A posting asks for | Where it is proven |
|---|---|
| dbt, incremental and dimensional modeling | [CS-01](case-studies/01-multi-client-dbt-dagster-platform.md) (43 models, 241 tests), [CS-04](case-studies/04-lakehouse-every-15-minutes.md) (`d_` / `f_` Gold, incremental merge), [reference stack](reference-stack/README.md) (runnable star schema: `dim_` / `fct_` marts next to Gold) |
| Snowflake, Redshift and other warehouses | [CS-01](case-studies/01-multi-client-dbt-dagster-platform.md), [CS-04](case-studies/04-lakehouse-every-15-minutes.md) (Redshift first, then Snowflake on Iceberg), [reference stack](reference-stack/README.md) (DuckDB) |
| Ingestion: Fivetran, Airbyte, CDC | [CS-01](case-studies/01-multi-client-dbt-dagster-platform.md) (Fivetran, n8n), [CS-04](case-studies/04-lakehouse-every-15-minutes.md) (Airbyte CDC into Iceberg) |
| Orchestration | [CS-01](case-studies/01-multi-client-dbt-dagster-platform.md) (Dagster, rebuilds only what changed), [CS-04](case-studies/04-lakehouse-every-15-minutes.md) (scheduled builds on AWS) |
| Data quality, testing and CI/CD | [CS-01](case-studies/01-multi-client-dbt-dagster-platform.md) (6 required checks), [CS-02](case-studies/02-producer-consumer-contract.md) (contracts, shadow builds), [reference stack](reference-stack/README.md) (CI from a fresh clone) |
| Data governance: access, ownership, contracts, cost attribution | [CS-01](case-studies/01-multi-client-dbt-dagster-platform.md) (least privilege, cost owned per client), [CS-02](case-studies/02-producer-consumer-contract.md) (versioned contracts), [CS-05](case-studies/05-agentic-extraction-platform.md) (LGPD) |
| BI and stakeholder-facing analytics | [CS-03](case-studies/03-inventory-intelligence-product.md), [CS-07](case-studies/07-self-service-bi-and-design-process.md) (Power BI, PL-300, 200+ users) |
| AI on data: semantic layer, text-to-SQL, MCP, LLM extraction | [CS-01](case-studies/01-multi-client-dbt-dagster-platform.md) (MCP server over Gold), [CS-03](case-studies/03-inventory-intelligence-product.md) (text-to-SQL over a semantic view), [CS-04](case-studies/04-lakehouse-every-15-minutes.md) (text-to-SQL with golden queries), [CS-05](case-studies/05-agentic-extraction-platform.md), [reference stack](reference-stack/README.md#connect-an-ai-agent-over-mcp) (runnable: a read-only MCP server over the dbt Semantic Layer, with a 27-question evaluation set in CI) |
| AI-assisted engineering with judgment (Claude Code) | [CS-06](case-studies/06-agentic-delivery-at-scale.md), [Playbook](practices/agentic-delivery-playbook.md) |
| Python | [CS-01](case-studies/01-multi-client-dbt-dagster-platform.md) (151 pytest tests), [CS-05](case-studies/05-agentic-extraction-platform.md), [reference stack](reference-stack/README.md) (152 pytest tests) |
| Working with stakeholders | [CS-03](case-studies/03-inventory-intelligence-product.md) (acceptance with the planner), [Method](practices/requirements-and-design-thinking.md) |

---

## Case studies

Each one opens with a box: the problem, what I built, the business result, my role and the stack. The technical
detail comes after it.

### Analytics engineering

| # | Case study | Business result |
|---|---|---|
| 01 | [Multi-client dbt + Dagster platform on Snowflake](case-studies/01-multi-client-dbt-dagster-platform.md) | One set of metric definitions across five sales channels; purchasing moved from spreadsheets fed by five marketplace exports to one tested engine |
| 04 | [A lakehouse that rebuilds every 15 minutes](case-studies/04-lakehouse-every-15-minutes.md) | The Airbyte load that took 74% of Snowflake compute dropped to about zero; about $133k of missing cost restored; Power BI at most 15 minutes behind |
| 02 | [The contract between the pipeline and the app](case-studies/02-producer-consumer-contract.md) | The app and the pipeline show the same number; the central-warehouse purchase recommendation fell 17.8% once double-counted demand was removed |
| 07 | [Self-service BI and the design process](case-studies/07-self-service-bi-and-design-process.md) | 200+ users on 20+ dashboards at ICL with manual work down 60%; manual reporting down 70% at Siemens Healthineers |
| 03 | [StockSync Pro: an inventory intelligence product](case-studies/03-inventory-intelligence-product.md) | The weekly buy for five channels from one screen, every number matching the warehouse |

Also at 360BI, without a case study yet: large-scale web-scraping infrastructure and a vehicle-auction platform
built in partnership with B3 (Brazil's stock exchange), both for Brazilian enterprise partners.

### Beyond analytics engineering

Product and AI engineering, including my own legal-tech startup.

| # | Case study | Business result |
|---|---|---|
| 05 | [Laboris AI: litigation intelligence from court documents](case-studies/05-agentic-extraction-platform.md) | In a 155-case benchmark of initial petitions, 86% was published automatically with every value traceable to the text; provisions within 12% of what was actually paid |
| 06 | [Agentic delivery at scale](case-studies/06-agentic-delivery-at-scale.md) | Prototype to a live platform in five months; every pull request rebuilds the database from zero and proves tenant isolation |

- [Agentic delivery playbook](practices/agentic-delivery-playbook.md): how AI agents ship inside a governed
  repository, with the rules enforced by CI rather than by memory, and the lessons that shaped them.

## Two kinds of surface, side by side

The same data platform serves an **analytical** surface (explore, compare, drill) and an **actionable** one
(what to buy, how much, why). Both pages below are synthetic-data reproductions of production dashboards,
written for this portfolio; the sources are in [`demos/`](demos/README.md).

| Analytical · Sales Overview (Power BI design) | Actionable · Command Panel and Purchase Guide |
|---|---|
| [![Sales overview](assets/sales-overview-powerbi-design.png)](assets/sales-overview-powerbi-design.png) | [![Command panel](assets/command-panel-purchase-guide.png)](assets/command-panel-purchase-guide.png) |
| Five KPI tiles against last month, Today / MTD / YTD switches, hourly sales, category, fulfillment and brand bars, product and customer tables, a customer map. The reader explores. | Three purchasing channels and two transfer channels in one glance; then the lines to buy, the status rule, and the recommendation parcel by parcel with the Gold column each parcel came from. The reader acts. |

## Reference stack (runnable)

[`reference-stack/`](reference-stack/README.md) reproduces the patterns above on synthetic data, written from
scratch for this portfolio: a dbt project on DuckDB with Bronze, Silver and Gold layers and a star schema next to
Gold; late corrections and cancellations built into the data on purpose; enforced contracts and 78 data tests; a
dbt Semantic Layer with 19 metrics; a read-only MCP server that lets an AI agent query those metrics, checked by a
27-question evaluation set; SQL lint; and a CI job that builds and checks all of it from a fresh clone on every
pull request. Clone, then follow [Try it in five minutes](reference-stack/README.md#try-it-in-five-minutes)
(`pip install`, `dbt deps`, `dbt build`, `python -m pytest`). The [roadmap](reference-stack/ROADMAP.md) lists what
comes next.

## Method

- [Requirements and design thinking](practices/requirements-and-design-thinking.md): how a need becomes a spec, a
  contract, a surface and an acceptance table.

## Evidence policy

- Production code for clients is proprietary and stays private. What is public here: architecture, practices,
  measured outcomes, sanitized artifacts, and the reference stack I wrote to reproduce the patterns.
- Every number in a case study was measured in the system it describes (test counts, line counts, row counts,
  cost) and is dated where it matters.
- Client names appear only where they are already public in my CV; otherwise the client is described by sector.
- Laboris AI's methods are proprietary: [CS-05](case-studies/05-agentic-extraction-platform.md) shows the problem,
  the outcomes and the architecture at block level, and the detail is for technical interviews.

## How this repository is maintained

Every change arrives by pull request with a Conventional Commits title, squash-merged, and the `checks` workflow
runs the three checks a reader would run by hand: relative links resolve, every Mermaid diagram parses and renders
in the real library, and the demo pages load without an error (`npm run check`). The `reference-stack` workflow
builds the dbt project from a fresh clone in two loads and a rerun, compares the committed samples with the build,
lints the SQL, validates the semantic layer against the warehouse, and runs pytest with the 27-question evaluation
set of the MCP server. Versions and
dates are in the [changelog](CHANGELOG.md). Code is MIT; written content and diagrams are
[CC BY-NC-ND 4.0](LICENSE-CONTENT.md).
