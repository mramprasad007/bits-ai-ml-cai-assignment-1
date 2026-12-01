"""Shared fixtures. The real catalogue, embedding model and FAISS index are used (no mocks of retrieval);
memory goes to a temporary SQLite file and the LLM is disabled unless a test injects a stub."""

from __future__ import annotations

import pytest

from advisor.config import get_settings


@pytest.fixture(scope="session")
def settings(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("advisor")
    return get_settings(memory_db=tmp / "memory.sqlite3", trace_path=tmp / "traces.jsonl", llm_api_key=None)


@pytest.fixture(scope="session")
def advisor(settings):
    from advisor.orchestrator import Advisor
    return Advisor(settings)


@pytest.fixture(scope="session")
def searcher(advisor):
    return advisor.searcher


@pytest.fixture(scope="session")
def products(advisor):
    return advisor.products
