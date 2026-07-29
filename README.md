# AI Agent Observability Starter

A production-ready reference implementation of a **LangGraph text-to-SQL agent** wired up with full observability — LangSmith distributed tracing, structured JSON logging, RAGAS evaluation metrics, and a live Streamlit dashboard. Built on a concrete e-commerce use case with a self-contained SQLite database so you can run it in five minutes without any external dependencies beyond an LLM.

This is not a demo of what *could* be built. It is the minimum observable setup that a team shipping an LLM-powered data agent to real users actually needs.

---

## What This Repo Solves

Most LLM agent tutorials show you how to get an answer. They skip the three harder questions that appear the moment a real user hits your endpoint:

- **Did the agent behave correctly?** (RAGAS evaluation)
- **Why did it take 4 seconds on that one query?** (LangSmith tracing + structured logs)
- **Is quality degrading over time?** (metrics dashboard)

This repo answers all three, using a text-to-SQL agent as the concrete use case.

---

## Project Structure

```
ai-agent-observability-starter/
├── src/
│   ├── agent/
│   │   ├── state.py          # AgentState TypedDict
│   │   ├── nodes.py          # Node functions: schema, SQL gen, execution, formatting
│   │   └── graph.py          # LangGraph StateGraph wiring + run_agent()
│   ├── database/
│   │   ├── creator.py        # Auto-creates e-commerce SQLite + deterministic seed data
│   │   └── manager.py        # Schema inspection and safe query execution
│   ├── llm/
│   │   └── factory.py        # get_llm(provider) → Ollama | OpenAI | Claude
│   └── observability/
│       ├── logger.py         # structlog → JSON to logs/agent.log
│       ├── tracer.py         # LangSmith environment setup
│       └── metrics.py        # MetricsStore (SQLite) + evaluate_with_ragas()
├── dashboard/
│   └── app.py                # Streamlit: query UI + latency, RAGAS, history charts
├── examples/
│   └── sample_queries.py     # 18 catalogued queries across 5 difficulty groups
├── data/                     # Auto-created SQLite databases
├── logs/                     # Structured JSON log output
├── metrics/                  # Metrics database
├── config.py                 # All settings, reads .env
├── main.py                   # Typer CLI
└── requirements.txt
```

---

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure your environment

```bash
cp .env.example .env
# Edit .env — minimum required: set LLM_PROVIDER
```

### 3. Create the database

```bash
python main.py init-db
```

This creates `data/ecommerce.db` — a SQLite database with 7 product categories, ~45 products, 50 randomised customers, 150 orders, plus deterministic named records (Alice Nguyen, Bob Okafor, Carol Schmidt, etc.) so demo queries return recognisable, predictable results.

### 4. Run a query

```bash
# Default: Ollama + llama3.1 (no API key needed)
python main.py query "What are the top 5 customers by total order value?"

# OpenAI
python main.py query "Which categories had the most cancellations?" --provider openai

# Anthropic Claude
python main.py query "Show daily revenue for the last 30 days." --provider claude
```

### 5. Launch the dashboard

```bash
python main.py dashboard
# or directly:
streamlit run dashboard/app.py
```

---

## LLM Options

| Provider | Default model | Requires |
|---|---|---|
| `ollama` *(default)* | `llama3.1` | [Ollama](https://ollama.ai) running locally |
| `openai` | `gpt-4o-mini` | `OPENAI_API_KEY` in `.env` |
| `claude` | `claude-haiku-4-5-20251001` | `ANTHROPIC_API_KEY` in `.env` |

Switch provider at runtime with `--provider` on any command, or set `LLM_PROVIDER=` in `.env`.

---

## CLI Commands

```bash
# Single query
python main.py query "Your question here" [--provider ollama|openai|claude] [--model MODEL] [--no-ragas]

# Restrict the agent to specific tables
python main.py query "Total revenue from electronics?" --tables categories,products,order_items,orders

# Interactive chat loop
python main.py chat [--provider PROVIDER] [--tables TABLE1,TABLE2]

# Show database schema (optionally filtered)
python main.py schema
python main.py schema --tables customers,orders

# Create / reset demo database
python main.py init-db [PATH] [--overwrite]

# Launch Streamlit dashboard
python main.py dashboard
```

**`--tables` flag** restricts the schema context passed to the LLM, so it only generates SQL for the tables you specify. This is useful when connecting to a large existing database where exposing every table would overflow the context window or confuse the model. You can also set `TABLE_NAMES=` in `.env` as a permanent default.

### Sample query runner

```bash
# Run all 18 catalogued sample queries
python examples/sample_queries.py

# Run a specific group: basic | joins | analytics | named | advanced
python examples/sample_queries.py --group analytics

# Interactive mode — ask your own questions
python examples/sample_queries.py --interactive

# List available queries without running them
python examples/sample_queries.py --list
```

---

## Observability Stack

### LangSmith Tracing

Set `LANGSMITH_API_KEY` in `.env`. Every LangGraph node — schema retrieval, SQL generation, execution, response formatting — appears as a child span in LangSmith automatically. No instrumentation code required. The tracer module just sets the right environment variables before the agent runs.

### Structured Logging

All agent activity is logged as JSON to `logs/agent.log` via `structlog`. Each log line includes the event name, node name, latency, and relevant payload (SQL query, row count, error). Use `jq` or any log aggregator to filter, alert, or ship to a SIEM.

```bash
cat logs/agent.log | python -m json.tool | grep '"event"'
```

### RAGAS Evaluation

After each query, two reference-free metrics are computed using the same LLM you're already using:

- **Answer Relevancy** — does the natural language answer actually address the question?
- **Faithfulness** — is every claim in the answer grounded in the retrieved schema and query result?

Scores are stored per-query in `metrics/metrics.db` and graphed in the dashboard. You can disable evaluation with `--no-ragas` or `RAGAS_ENABLED=false` when you need lower latency.

---

## Architectural Decisions

### Why LangGraph instead of a simple LLM chain?

The retry loop is the answer. A single LLM call that generates SQL fails silently on invalid queries — you get an exception and no useful feedback to the user. LangGraph makes the error-recovery path explicit: `execute_sql` detects the failure, increments a retry counter in `AgentState`, and routes back to `generate_sql` with the error message included in the prompt. The graph structure makes this visible and testable as a first-class flow, not a hidden `try/except` buried in application code.

The secondary reason is observability. LangGraph exposes node names to LangSmith, so your trace shows `retrieve_schema → generate_sql → execute_sql → format_response` as distinct spans with individual latencies. With a flat chain you see one blob.

### Why SQLite for the metrics store?

The metrics database and the application database are both SQLite, which is an intentional choice for a starter template. SQLite requires zero infrastructure, ships with Python, and handles the write load of an agent that might answer thousands of queries per day without issue. When you need to scale to multiple workers or retain years of history, swap `MetricsStore` for a Postgres or BigQuery backend — the interface (`record()`, `recent()`, `summary()`) stays the same.

### Why structlog over the standard `logging` module?

Structured logs are queryable. When an incident happens at 2 AM and you need to find all queries where the SQL retry count exceeded 2 in the last hour, `jq '.[] | select(.sql_retry_count > 2)'` on a JSON log file is faster than grepping unstructured text. `structlog` also makes it trivial to add context (node name, provider, latency) to every line without passing a logger instance through every function.

### Why RAGAS reference-free metrics?

Ground-truth evaluation (comparing the model's answer to a known correct answer) is expensive to maintain — someone has to write and keep the ground truths up to date. Reference-free metrics like answer relevancy and faithfulness use the LLM itself as a judge, which is imperfect but scales to every query automatically. The goal here is trend detection, not certification: if your faithfulness score drops from 0.92 to 0.71 after a model update, that is a signal worth investigating even if neither number is "ground truth."

---

## What Breaks in Production (And Why)

**Schema drift.** The agent retrieves the schema at query time. If a column is renamed or a table is dropped, the LLM will generate SQL that references the old name, execution will fail, and the retry loop will burn tokens trying to fix an unfixable query. The fix is to version your schema string and alert when it changes.

**Token limits on wide schemas.** A database with 40+ tables and hundreds of columns will overflow the context window during schema retrieval. The current implementation passes the full schema as a string. In production you need semantic schema filtering — embed the table descriptions and retrieve only the tables relevant to the question.

**RAGAS latency at scale.** Each RAGAS evaluation fires 4–6 additional LLM calls. At low query volumes this is fine. At 100 queries per hour it doubles your LLM spend. Move evaluation to an async background job (e.g., a queue worker) so it never touches the user-facing latency path.

**Ollama cold starts.** The first query after Ollama launches takes 5–15 seconds to load the model into VRAM. Subsequent queries are fast. This surprises users who see fast demo numbers and then a slow first production hit. Warm the model at startup with a dummy query.

**SQLite write contention.** The metrics database uses SQLite with WAL mode off by default. If multiple workers write simultaneously (e.g., Streamlit + CLI running concurrently), you will see `database is locked` errors. Either enable WAL mode (`PRAGMA journal_mode=WAL`) or move to a server database.

---

## How Teams Like Ours Use This Pattern in Enterprise Deployments

At **Kanerika**, we deploy LangGraph-based agents against enterprise data warehouses — Snowflake, BigQuery, Databricks — where the underlying schema contains hundreds of tables and the questions come from business analysts who have no SQL knowledge. The pattern in this repo is the foundation: a stateful graph with explicit retry paths, LangSmith tracing for every span, and per-query evaluation scores that feed into a quality SLA dashboard reviewed by the AI engineering team weekly.

What changes at enterprise scale: schema retrieval becomes a vector search over table embeddings rather than a full dump; the metrics store becomes a BigQuery dataset rather than SQLite; and the RAGAS evaluations run asynchronously in a Pub/Sub consumer so they never add latency to the analyst's experience. The agent graph itself barely changes. That stability is the point — the LangGraph abstraction holds up from a local prototype to a multi-tenant deployment serving thousands of queries per day, and the observability wiring means you know exactly when and why quality degrades.

---

## Environment Variables Reference

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | `ollama` \| `openai` \| `claude` |
| `OLLAMA_MODEL` | `llama3.1` | Model name served by Ollama |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server URL |
| `OPENAI_API_KEY` | — | Required when `LLM_PROVIDER=openai` |
| `OPENAI_MODEL` | `gpt-4o-mini` | OpenAI model name |
| `ANTHROPIC_API_KEY` | — | Required when `LLM_PROVIDER=claude` |
| `ANTHROPIC_MODEL` | `claude-haiku-4-5-20251001` | Anthropic model name |
| `DATABASE_PATH` | *(auto)* | SQLite path; leave empty to auto-create |
| `TABLE_NAMES` | *(all)* | Comma-separated tables to expose to the agent |
| `LANGSMITH_API_KEY` | — | LangSmith API key for tracing |
| `LANGSMITH_PROJECT` | `ai-agent-observability` | LangSmith project name |
| `RAGAS_ENABLED` | `true` | Set `false` to skip evaluation |
| `LOG_LEVEL` | `INFO` | `DEBUG` \| `INFO` \| `WARNING` |
| `LOG_FILE` | `logs/agent.log` | Structured log output path |
| `MAX_SQL_RETRIES` | `3` | Max SQL regeneration attempts on error |

---

## Database Schema

```
categories  (id, name, description)
products    (id, name, category_id → categories, price, stock, created_at)
customers   (id, name, email, city, country, joined_at)
orders      (id, customer_id → customers, status, total, created_at)
order_items (id, order_id → orders, product_id → products, quantity, unit_price)
```

The database is populated with ~45 products across 7 categories, 50 randomised customers, 150 orders with 1–5 line items each, plus 5 named anchor customers with deterministic order histories — Alice Nguyen, Bob Okafor, Carol Schmidt, David Park, and Elena Rossi — so queries like *"What did Carol Schmidt buy?"* return meaningful results without depending on random seed alignment.

---

## License

MIT


---

Learn more about Kanerika's enterprise AI services → [kanerika.com](https://kanerika.com/)
