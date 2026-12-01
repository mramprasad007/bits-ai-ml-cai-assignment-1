"""Owner: Keerthi Lokesh Sai Arjun (2025aa05722) - L6 ingestion, index and memory-aware semantic search."""

import json

import pytest

from advisor.retrieval.ingest import SECTIONS, build_chunks, load_catalogue
from advisor.retrieval.search import check_filters, effective_rate


def test_catalogue_validation_and_chunking(settings):
    products = load_catalogue(settings.catalogue_path)
    chunks = build_chunks(products)
    assert len(products) == 31
    assert len(chunks) == 31 * len(SECTIONS)
    assert chunks[0].chunk_id == "SAV-01#overview" and "Keywords:" in chunks[0].text


def test_invalid_catalogue_is_rejected(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"products": [{"id": "X-01", "bank": "b", "name": "n", "category": "boat_loan",
                                             "sections": {}, "tags": []}]}))
    with pytest.raises(ValueError, match="unknown category"):
        load_catalogue(bad)


def test_index_is_persisted_with_catalogue_hash(advisor, settings):
    meta = json.loads((settings.index_dir / "meta.json").read_text())
    assert meta["n_chunks"] == 155 and meta["dim"] == 384 and meta["model"] == settings.embedding_model


@pytest.mark.parametrize("query,category,expected_top", [
    ("credit card with unlimited airport lounge access worldwide", "credit_card", "CC-05"),
    ("zero balance account opened through video KYC on the mobile app", "savings_account", "SAV-04"),
    ("tax saving deposit under section 80C", "fixed_deposit", "FD-02"),
    ("loan for a coding bootcamp without collateral", "education_loan", "EL-02"),
    ("transfer my existing home loan to a lower rate", "home_loan", "HL-03"),
])
def test_semantic_search_finds_the_right_product(searcher, query, category, expected_top):
    r = searcher.search(query, {"category": category})
    assert r.ids[0] == expected_top, (r.ids, r.best_similarity)


def test_search_without_category_spans_categories(searcher):
    r = searcher.search("airport lounge access", {}, top_n=5)
    assert {"CC-05", "CC-03"} <= set(r.ids)


def test_memory_filters_exclude_ineligible_products(searcher):
    r = searcher.search("travel credit card with lounge", {"category": "credit_card", "monthly_income_inr": 80000})
    assert "CC-05" not in r.ids
    assert "CC-05" in r.excluded["needs a higher monthly income"]


def test_sorting_by_rate_uses_senior_rate(searcher, products):
    prof = {"category": "fixed_deposit", "age": 62, "senior_citizen": True, "tenure_months": 12}
    r = searcher.search("fixed deposit", prof, sort_by="rate_desc")
    rates = [effective_rate(products[i], prof) for i in r.ids]
    assert rates == sorted(rates, reverse=True) and r.ids[0] == "FD-04"
    assert "FD-02" in r.excluded["tenure not offered"]       # 5-year lock-in does not offer 12 months


def test_check_filters_reasons(products):
    assert check_filters(products["CC-05"], {"monthly_income_inr": 50000}) == ["needs a higher monthly income"]
    assert check_filters(products["SAV-06"], {"age": 30}) == ["minimum age not met"]
    assert check_filters(products["SAV-02"], {"max_min_balance_inr": 0}) == ["minimum balance above your limit"]
    assert check_filters(products["CC-01"], {"monthly_income_inr": 50000, "max_annual_fee_inr": 0}) == []


def test_follow_up_evidence_includes_requested_section(searcher):
    ev = searcher.product_evidence("what are the fees?", ["CC-03", "SAV-04"], sections=["fees"])
    for pid in ("CC-03", "SAV-04"):
        assert any(c.section == "fees" for c, _ in ev[pid])
