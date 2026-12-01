"""Central configuration. Every value can be overridden through environment variables (see .env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:  # python-dotenv is optional; the app works with plain environment variables too
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

ROOT = Path(__file__).resolve().parents[2]
if load_dotenv is not None:
    load_dotenv(ROOT / ".env")

# OpenAI-compatible endpoints. OpenAI, Groq and Google Gemini all expose the /chat/completions API,
# so one client covers the three providers the group can choose from.
PROVIDERS = {
    "openai": {"base_url": None, "default_model": "gpt-4o-mini"},
    "groq": {"base_url": "https://api.groq.com/openai/v1", "default_model": "llama-3.1-8b-instant"},
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai/", "default_model": "gemini-2.0-flash"},
}


def _env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    return value if value not in (None, "") else default


@dataclass
class Settings:
    # data + persistence
    catalogue_path: Path = field(default_factory=lambda: Path(_env("CATALOGUE_PATH", str(ROOT / "data/catalogue/products.json"))))
    index_dir: Path = field(default_factory=lambda: Path(_env("INDEX_DIR", str(ROOT / "data/index"))))
    memory_db: Path = field(default_factory=lambda: Path(_env("MEMORY_DB", str(ROOT / "data/memory.sqlite3"))))
    trace_path: Path = field(default_factory=lambda: Path(_env("TRACE_PATH", str(ROOT / "logs/traces.jsonl"))))

    # retrieval (L6)
    embedding_model: str = field(default_factory=lambda: _env("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"))
    top_k_chunks: int = field(default_factory=lambda: int(_env("TOP_K_CHUNKS", "40")))
    top_n_products: int = field(default_factory=lambda: int(_env("TOP_N_PRODUCTS", "3")))
    min_similarity: float = field(default_factory=lambda: float(_env("MIN_SIMILARITY", "0.45")))

    # generation (L2/L3)
    llm_provider: str = field(default_factory=lambda: (_env("LLM_PROVIDER", "openai") or "openai").lower())
    llm_api_key: str | None = field(default_factory=lambda: _env("LLM_API_KEY"))
    llm_model: str | None = field(default_factory=lambda: _env("LLM_MODEL"))
    llm_timeout_s: float = field(default_factory=lambda: float(_env("LLM_TIMEOUT_S", "20")))
    llm_max_tokens: int = field(default_factory=lambda: int(_env("LLM_MAX_TOKENS", "450")))

    # conversation
    history_window: int = field(default_factory=lambda: int(_env("HISTORY_WINDOW", "6")))
    max_input_chars: int = field(default_factory=lambda: int(_env("MAX_INPUT_CHARS", "500")))

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key) and self.llm_provider in PROVIDERS

    @property
    def resolved_model(self) -> str:
        return self.llm_model or PROVIDERS.get(self.llm_provider, PROVIDERS["openai"])["default_model"]

    @property
    def llm_base_url(self) -> str | None:
        return _env("LLM_BASE_URL", PROVIDERS.get(self.llm_provider, {}).get("base_url"))


def get_settings(**overrides) -> Settings:
    s = Settings()
    for k, v in overrides.items():
        setattr(s, k, v)
    return s
