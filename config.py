import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent


class Config:
    # ── LLM ───────────────────────────────────────────────────────────────────
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "ollama")
    OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "llama3.1")
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    ANTHROPIC_MODEL: str = os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001")
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")

    # ── Database ──────────────────────────────────────────────────────────────
    DATABASE_PATH: str = os.getenv("DATABASE_PATH", "")
    DEFAULT_DB_PATH: str = str(BASE_DIR / "data" / "ecommerce.db")
    # Comma-separated table names to expose to the agent; empty = all tables.
    TABLE_NAMES: list[str] = [
        t.strip() for t in os.getenv("TABLE_NAMES", "").split(",") if t.strip()
    ]

    @classmethod
    def get_database_path(cls) -> str:
        return cls.DATABASE_PATH if cls.DATABASE_PATH else cls.DEFAULT_DB_PATH

    # ── LangSmith ─────────────────────────────────────────────────────────────
    LANGSMITH_TRACING: bool = os.getenv("LANGSMITH_TRACING", "true").lower() == "true"
    LANGSMITH_API_KEY: str = os.getenv("LANGSMITH_API_KEY", os.getenv("LANGCHAIN_API_KEY", ""))
    LANGSMITH_PROJECT: str = os.getenv("LANGSMITH_PROJECT", os.getenv("LANGCHAIN_PROJECT", "ai-agent-observability"))

    # ── Observability ─────────────────────────────────────────────────────────
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_FILE: str = os.getenv("LOG_FILE", str(BASE_DIR / "logs" / "agent.log"))
    METRICS_DB_PATH: str = os.getenv("METRICS_DB_PATH", str(BASE_DIR / "metrics" / "metrics.db"))

    # ── RAGAS ─────────────────────────────────────────────────────────────────
    RAGAS_ENABLED: bool = os.getenv("RAGAS_ENABLED", "true").lower() == "true"
    # Per-metric timeout in seconds. Local Ollama is slow; raise this if you
    # see TimeoutError in the RAGAS executor. Each metric gets this budget.
    RAGAS_TIMEOUT: int = int(os.getenv("RAGAS_TIMEOUT", "600"))

    # ── Agent ─────────────────────────────────────────────────────────────────
    MAX_SQL_RETRIES: int = int(os.getenv("MAX_SQL_RETRIES", "3"))
