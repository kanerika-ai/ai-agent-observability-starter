"""CLI entry point for the text-to-SQL observability agent."""

import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table

from config import Config

app = typer.Typer(help="Text-to-SQL AI Agent with full observability", add_completion=False)
console = Console()

_PROVIDER_HELP = "LLM provider: ollama | openai | claude"
_MODEL_HELP = (
    f"Model name — defaults come from config: "
    f"ollama={Config.OLLAMA_MODEL}, "
    f"openai={Config.OPENAI_MODEL}, "
    f"claude={Config.ANTHROPIC_MODEL}"
)
_TABLES_HELP = (
    "Comma-separated table names to expose to the agent. "
    "Leave empty to use all tables (or TABLE_NAMES from .env)."
)


def _boot():
    from src.observability.logger import setup_logging
    from src.observability.tracer import setup_langsmith

    setup_logging()
    setup_langsmith()


def _parse_tables(tables_str: Optional[str]) -> Optional[list[str]]:
    """Convert comma-separated string to list, or None if not provided."""
    if not tables_str:
        return None
    return [t.strip() for t in tables_str.split(",") if t.strip()]


# ── Commands ──────────────────────────────────────────────────────────────────

@app.command()
def query(
    question: str = typer.Argument(..., help="Natural language question to ask"),
    provider: Optional[str] = typer.Option(None, "--provider", "-p", help=_PROVIDER_HELP),
    model: Optional[str] = typer.Option(None, "--model", "-m", help=_MODEL_HELP),
    tables: Optional[str] = typer.Option(None, "--tables", "-t", help=_TABLES_HELP),
    ragas: bool = typer.Option(True, "--ragas/--no-ragas",
        help="Run RAGAS evaluation after the query"),
    db_path: Optional[str] = typer.Option(None, "--db", help="SQLite database path"),
):
    """Run a single natural-language query against the database."""
    _boot()

    from src.agent.graph import run_agent
    from src.database.manager import DatabaseManager
    from src.llm.factory import get_llm
    from src.observability.metrics import MetricsStore, evaluate_with_ragas

    db = DatabaseManager(db_path, table_names=_parse_tables(tables))
    llm = get_llm(provider, **({} if not model else {"model": model}))

    console.print(Panel(f"[bold cyan]{question}[/bold cyan]", title="Question"))
    if db._table_filter:
        console.print(f"[dim]Tables in scope: {', '.join(db._table_filter)}[/dim]")

    with console.status("Running agent…"):
        state = run_agent(question=question, db=db, llm=llm)

    if state.get("error") and not state.get("response"):
        console.print(f"[red]Error:[/red] {state['error']}")
        raise typer.Exit(1)

    sql = state.get("sql_query", "")
    if sql:
        console.print(Syntax(sql, "sql", theme="monokai", line_numbers=False))

    result = state.get("sql_result", {})
    rows = result.get("rows", [])
    if rows:
        tbl = Table(title=f"Result ({result['row_count']} rows)", show_lines=True)
        for col in result.get("columns", []):
            tbl.add_column(col)
        for row in rows[:20]:
            tbl.add_row(*[str(v) for v in row.values()])
        console.print(tbl)

    console.print(Panel(state.get("response", ""), title="Answer", style="green"))

    if ragas and not state.get("error"):
        with console.status("Running RAGAS evaluation…"):
            scores = evaluate_with_ragas(
                question=state["question"],
                response=state.get("response", ""),
                schema=state.get("schema", ""),
                sql_query=state.get("sql_query", ""),
                sql_result=state.get("sql_result", {}),
                llm=llm,
            )
        if scores:
            state["evaluation"] = scores
            ar = scores.get("answer_relevancy")
            fa = scores.get("faithfulness")
            ar_str = f"{ar:.3f}" if ar is not None else "n/a"
            fa_str = f"{fa:.3f}" if fa is not None else "n/a"
            console.print(
                f"RAGAS  |  Answer Relevancy: [cyan]{ar_str}[/cyan]  "
                f"Faithfulness: [cyan]{fa_str}[/cyan]"
            )

    meta = state.get("metadata", {})
    console.print(
        f"[dim]Latency: {meta.get('wall_ms', 0):.0f} ms  |  "
        f"Tokens: {meta.get('token_count', '—')}  |  "
        f"Provider: {meta.get('llm_provider', provider or Config.LLM_PROVIDER)}[/dim]"
    )

    MetricsStore().record(state)


@app.command()
def chat(
    provider: Optional[str] = typer.Option(None, "--provider", "-p", help=_PROVIDER_HELP),
    model: Optional[str] = typer.Option(None, "--model", "-m", help=_MODEL_HELP),
    tables: Optional[str] = typer.Option(None, "--tables", "-t", help=_TABLES_HELP),
    db_path: Optional[str] = typer.Option(None, "--db", help="SQLite database path"),
):
    """Interactive chat loop — ask questions until you type 'exit'."""
    _boot()

    from src.agent.graph import run_agent
    from src.database.manager import DatabaseManager
    from src.llm.factory import get_llm
    from src.observability.metrics import MetricsStore

    db = DatabaseManager(db_path, table_names=_parse_tables(tables))
    llm = get_llm(provider, **({} if not model else {"model": model}))
    store = MetricsStore()

    hint = ""
    if db._table_filter:
        hint = f"\nTables in scope: [bold]{', '.join(db._table_filter)}[/bold]"

    console.print(Panel(
        "Type your questions below. Type [bold]exit[/bold] or [bold]quit[/bold] to stop.\n"
        "Type [bold]schema[/bold] to see the database schema." + hint,
        title="Text-to-SQL Chat"
    ))

    while True:
        try:
            question = typer.prompt("\n🔍 Question")
        except (KeyboardInterrupt, EOFError):
            break

        if question.lower() in ("exit", "quit", "q"):
            break
        if question.lower() == "schema":
            console.print(Syntax(db.get_schema(), "sql", theme="monokai"))
            continue
        if not question.strip():
            continue

        with console.status("Thinking…"):
            state = run_agent(question=question, db=db, llm=llm)

        if state.get("error") and not state.get("response"):
            console.print(f"[red]Error:[/red] {state['error']}")
            continue

        sql = state.get("sql_query", "")
        if sql:
            console.print(Syntax(sql, "sql", theme="monokai"))

        console.print(Panel(state.get("response", ""), style="green"))
        store.record(state)


@app.command()
def init_db(
    path: str = typer.Argument("data/ecommerce.db", help="Path for the new database"),
    overwrite: bool = typer.Option(False, "--overwrite", "-f",
        help="Overwrite if the database already exists"),
):
    """Create (or recreate) the demo e-commerce database."""
    _boot()
    from src.database.creator import create_dummy_database

    with console.status(f"Creating database at {path}…"):
        result = create_dummy_database(path, overwrite=overwrite)

    from src.database.manager import DatabaseManager
    db = DatabaseManager(result)
    table_list = ", ".join(db.all_tables())
    console.print(f"[green]✓[/green] Database ready: {result}")
    console.print(f"[dim]Tables created: {table_list}[/dim]")


@app.command()
def dashboard():
    """Launch the Streamlit observability dashboard."""
    import subprocess

    dashboard_path = str(Path(__file__).parent / "dashboard" / "app.py")
    console.print(f"[cyan]Launching dashboard:[/cyan] {dashboard_path}")
    subprocess.run([sys.executable, "-m", "streamlit", "run", dashboard_path], check=True)


@app.command()
def schema(
    db_path: Optional[str] = typer.Option(None, "--db", help="SQLite database path"),
    tables: Optional[str] = typer.Option(None, "--tables", "-t", help=_TABLES_HELP),
):
    """Print the database schema (all tables or a filtered subset)."""
    _boot()
    from src.database.manager import DatabaseManager

    db = DatabaseManager(db_path, table_names=_parse_tables(tables))
    if db._table_filter:
        console.print(f"[dim]Showing tables: {', '.join(db._table_filter)}[/dim]")
    console.print(Syntax(db.get_schema(), "sql", theme="monokai"))


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app()
