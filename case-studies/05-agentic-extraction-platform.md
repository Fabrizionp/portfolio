# CS-05 · Laboris AI: litigation intelligence from court documents

**Role:** Founder; product, architecture and engineering, hands-on.
**Product:** litigation intelligence for in-house legal teams at large employers that carry thousands of labor
lawsuits in Brazil.
**Period:** June 2026 to present.

## At a glance

| | |
|---|---|
| **Problem** | Large employers defend thousands of labor lawsuits one by one. Provisions are a percentage of the claimed amount that nobody trusts, new decisions and deadlines are found late, and the patterns that drive cost stay invisible. |
| **What I built** | A platform that follows every lawsuit in the portfolio and turns court documents into structured, decision-ready data with AI, checked before anything is published. |
| **Business result** | Legal teams see exposure, likely cost and what changed since their last visit. In a 155-case benchmark of initial petitions, 86% was published automatically with every value traceable to the document; back-tested provisions landed within 12% of what was actually paid, where the previous method was off by 2 to 7 times. |
| **My role** | Founder: product, architecture and engineering, from the first client conversations to production. |
| **Stack** | Python · PostgreSQL (Supabase) · LLMs behind quality gates · React + TypeScript · GitHub Actions |

## The problem

A large employer in Brazil may defend thousands of labor lawsuits at the same time. Each case is read and defended
on its own, so the questions that decide the money have no answer: which units generate the claims, which claims
courts tend to grant, what the portfolio will really cost. The provision is a percentage of the value claimed,
which everyone knows is not what will be paid, and a new decision or a deadline is often found late.

## What the platform does

- **Keeps the portfolio current.** It follows every case automatically and knows what changed since the user's last
  visit.
- **Reads court documents with AI, under quality gates.** Documents become structured data: what was claimed and
  how much, the outcome of each claim, settlements and court-approved damages calculations. A value is published only when it can be
  traced back to the document; anything uncertain goes to a human review queue, and approved values are locked.
- **Turns the data into decisions.** Exposure by unit, claim type and court; expected cost; where to contest and
  where to settle; provisions based on what is actually paid instead of what is claimed.
- **Helps prevent the next lawsuit.** The same data shows which practices and locations generate claims, so the
  company can fix the root cause instead of defending the same claim again.

## Architecture, at block level

```mermaid
%%{init: {"theme":"base","themeVariables":{"primaryColor":"#13223a","primaryTextColor":"#eef2f8","primaryBorderColor":"#2bc4dd","lineColor":"#7f8da6","secondaryColor":"#0f1b2e","tertiaryColor":"#1d2d48","clusterBkg":"#f3f6fb","clusterBorder":"#c7d0e0","titleColor":"#0f1b2e","fontFamily":"Segoe UI, Helvetica, Arial, sans-serif","fontSize":"14px"}}}%%
flowchart LR
    classDef source fill:#13223a,stroke:#4c8cf5,color:#eef2f8
    classDef gate   fill:#102a1f,stroke:#2ecc71,color:#d7ffe6
    classDef human  fill:#2a1a3a,stroke:#b48cf2,color:#efe6ff
    classDef agent  fill:#0f2a33,stroke:#2bc4dd,color:#dff8ff
    classDef serve  fill:#3a1a2a,stroke:#ec4899,color:#ffe1ee
    classDef store  fill:#1d2d48,stroke:#9aa6bb,color:#eef2f8

    subgraph F["1 · Follow"]
        SRC["Public court sources<br/>and client data"]:::source
        ING["Ingestion"]:::store
    end
    subgraph R["2 · Read"]
        AI["AI readers"]:::agent
        GATE{{"Quality gate<br/>traceable to the text"}}:::gate
    end
    subgraph S["3 · Serve"]
        PUB[("Published data<br/>with full history")]:::store
        REV["Human review<br/>approve or reopen"]:::human
        UI["Feed · agenda · case view"]:::serve
        AN["Analytics · provisions"]:::serve
    end

    SRC --> ING --> AI --> GATE
    GATE -->|passes| PUB
    GATE -->|uncertain| REV
    REV -->|approved, locked| PUB
    PUB --> UI
    PUB --> AN
```

## Measured

| Measure | Value |
|---|---|
| Automatic publishing | 86% of a 155-case benchmark of initial petitions published automatically, every value traceable to the text; the rest went to human review |
| Court-approved damages calculations | reconciled to the cent, or sent to review: never a guess |
| Provisions (litigation reserves) | back-tested against what was actually paid: within 12% in the mature year, where the previous method was off by 2 to 7 times |
| Freshness | most changed cases picked up on the same or the next day; every screen states when its data was last refreshed |
| Delivery | 500+ pull requests, 14 CI workflows, a test harness for every AI phase |

## Principles that hold the product together

1. A value the AI cannot trace to the document is not published.
2. People win: a manual correction is never overwritten, and every change keeps its history.
3. An alert must be right at the level the user sees it, or it is not shown as an alert.
4. Every screen says how fresh its data is.
5. AI cost is under control: daily ceilings and alarms.

## Governance (LGPD)

Every AI call runs in a Brazilian region, with personal identifiers masked before the call and one audit record
per call, purged after 24 months with the purge itself logged. Retention follows a matrix with a legal basis and a
term per category of data. Each client is isolated, and the end of a contract removes that client's data.

## Engineering practice

Fourteen CI workflows (parser tests, a schema and UI sync check, secret scanning, deploys gated by typecheck); harnesses that run each function against fakes of the database and of the model; every AI
phase ships with an acceptance query, a local test and a rollback.

> The detailed design (how cases are followed, how each type of document is read, the quality thresholds) is
> proprietary. I walk through it in technical interviews.

## Fit

Data ingestion · PostgreSQL · Python · LLM extraction behind quality gates · human-in-the-loop review ·
data governance (LGPD) · multi-client SaaS, isolated per client
