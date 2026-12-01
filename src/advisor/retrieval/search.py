"""L6 semantic retrieval with memory-aware filtering.

Search = semantic similarity (FAISS over section chunks) -> aggregate per product (best chunk) -> hard filters
taken from the remembered criteria (category, income/age eligibility, fee / balance / rate / tenure limits)
-> soft boost for remembered preferences -> optional sort ("highest interest") -> top-N with evidence chunks.

The filters are applied *after* the similarity search and the reasons are counted, so the assistant can say
*why* products were excluded ("2 cards need a higher income than yours") instead of just showing fewer results.

Owner: Keerthi Lokesh Sai Arjun (2025aa05722)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from advisor.memory.extractor import CATEGORY_LABELS, DEPOSIT_CATEGORIES, LOAN_CATEGORIES
from advisor.retrieval.index import VectorIndex
from advisor.retrieval.ingest import Chunk

PREFERENCE_BOOST = 0.03      # per matching preference tag
MAX_PREFERENCE_BOOST = 0.09


@dataclass
class ProductHit:
    product: dict
    score: float                       # final ranking score
    similarity: float                  # best chunk cosine similarity
    evidence: list[tuple[Chunk, float]] = field(default_factory=list)
    matched_preferences: list[str] = field(default_factory=list)

    @property
    def pid(self) -> str:
        return self.product["id"]


@dataclass
class SearchResult:
    hits: list[ProductHit]
    best_similarity: float
    candidates: int                         # products that passed the similarity stage
    excluded: dict[str, list[str]]          # reason -> product ids removed by filters
    applied_filters: dict[str, Any]
    sort_by: str | None
    query: str

    @property
    def ids(self) -> list[str]:
        return [h.pid for h in self.hits]


def is_senior(profile: dict) -> bool:
    return bool(profile.get("senior_citizen")) or (profile.get("age") or 0) >= 60


def effective_rate(product: dict, profile: dict) -> float | None:
    """Senior citizens get the senior rate on deposits where the product has one."""
    if is_senior(profile) and product.get("senior_rate_pct") is not None:
        return product["senior_rate_pct"]
    return product.get("rate_pct")


def check_filters(product: dict, profile: dict) -> list[str]:
    """Return the list of reasons why a product does NOT satisfy the remembered criteria (empty = passes)."""
    reasons = []
    cat = product["category"]
    income = profile.get("monthly_income_inr")
    if income is not None and (product.get("min_monthly_income_inr") or 0) > income:
        reasons.append("needs a higher monthly income")
    age = profile.get("age")
    if age is not None:
        if product.get("min_age") and age < product["min_age"]:
            reasons.append("minimum age not met")
        if product.get("max_age") and age > product["max_age"]:
            reasons.append("above the maximum age")
    elif profile.get("senior_citizen") is False and (product.get("min_age") or 0) >= 60:
        reasons.append("senior citizens only")
    # unknown age: senior-only products are kept; the answer then states the age condition from §eligibility
    if cat == "credit_card" and profile.get("max_annual_fee_inr") is not None:
        if (product.get("annual_fee_inr") or 0) > profile["max_annual_fee_inr"]:
            reasons.append("annual fee above your limit")
    if cat == "savings_account" and profile.get("max_min_balance_inr") is not None:
        if (product.get("min_balance_inr") or 0) > profile["max_min_balance_inr"]:
            reasons.append("minimum balance above your limit")
    rate = effective_rate(product, profile)
    if cat in DEPOSIT_CATEGORIES and profile.get("min_rate_pct") is not None and rate is not None:
        if rate < profile["min_rate_pct"]:
            reasons.append("interest rate below your minimum")
    if cat in LOAN_CATEGORIES and profile.get("max_rate_pct") is not None and rate is not None:
        if rate > profile["max_rate_pct"]:
            reasons.append("starting interest rate above your maximum")
    tenure = profile.get("tenure_months")
    if tenure and cat in (DEPOSIT_CATEGORIES | LOAN_CATEGORIES) and product.get("tenure_min_months"):
        if not (product["tenure_min_months"] <= tenure <= (product.get("tenure_max_months") or tenure)):
            reasons.append("tenure not offered")
    amount = profile.get("amount_inr")
    if amount and cat in (LOAN_CATEGORIES | {"fixed_deposit", "recurring_deposit"}):
        if product.get("max_amount_inr") and amount > product["max_amount_inr"]:
            reasons.append("amount above the product maximum")
        if product.get("min_amount_inr") and amount < product["min_amount_inr"] and cat in LOAN_CATEGORIES:
            reasons.append("amount below the product minimum")
    return reasons


class ProductSearcher:
    def __init__(self, index: VectorIndex, products: dict[str, dict], top_k_chunks: int = 40,
                 min_similarity: float = 0.30):
        self.index = index
        self.products = products
        self.top_k_chunks = top_k_chunks
        self.min_similarity = min_similarity

    @staticmethod
    def contextual_query(user_text: str, profile: dict) -> str:
        """Query rewriting with memory: a follow-up like "which ones pay the most?" carries no topic on its
        own, so the remembered category and preferences are appended before embedding."""
        extra = []
        if profile.get("category"):
            extra.append(CATEGORY_LABELS[profile["category"]])
        if profile.get("preferences"):
            extra.extend(p.replace("_", " ") for p in profile["preferences"])
        return user_text if not extra else f"{user_text} ({'; '.join(extra)})"

    def search(self, user_text: str, profile: dict, sort_by: str | None = None, top_n: int = 3,
               categories: set[str] | None = None) -> SearchResult:
        """categories=None -> use the remembered category (or search everything if none is remembered)."""
        if categories is None and profile.get("category"):
            categories = {profile["category"]}
        query = self.contextual_query(user_text, profile if categories and profile.get("category") in categories else
                                      {k: v for k, v in profile.items() if k != "category"})
        scored = self.index.search(query, self.top_k_chunks if not categories else self.index.index.ntotal)

        # aggregate chunk scores per product
        per_product: dict[str, list[tuple[Chunk, float]]] = {}
        for chunk, s in scored:
            if categories and self.products[chunk.product_id]["category"] not in categories:
                continue
            per_product.setdefault(chunk.product_id, []).append((chunk, s))

        best = max((v[0][1] for v in per_product.values()), default=0.0)
        excluded: dict[str, list[str]] = {}
        hits: list[ProductHit] = []
        prefs = set(profile.get("preferences") or [])
        for pid, chunks in per_product.items():
            product = self.products[pid]
            reasons = check_filters(product, profile)
            if reasons:
                for r in reasons:
                    excluded.setdefault(r, []).append(pid)
                continue
            sim = chunks[0][1]
            matched = sorted(prefs & set(product["tags"]))
            score = sim + min(MAX_PREFERENCE_BOOST, PREFERENCE_BOOST * len(matched))
            hits.append(ProductHit(product, score, sim, chunks[:3], matched))

        hits.sort(key=lambda h: -h.score)
        if sort_by == "rate_desc":
            hits.sort(key=lambda h: -(effective_rate(h.product, profile) or 0))
        elif sort_by == "rate_asc":
            hits.sort(key=lambda h: effective_rate(h.product, profile) or 1e9)
        elif sort_by == "fee_asc":
            hits.sort(key=lambda h: (h.product.get("annual_fee_inr") or 0, -h.score))

        filters = {k: profile[k] for k in ("category", "monthly_income_inr", "age", "senior_citizen",
                                           "max_annual_fee_inr", "max_min_balance_inr", "min_rate_pct",
                                           "max_rate_pct", "tenure_months", "amount_inr") if k in profile}
        if categories:
            filters["category"] = ", ".join(sorted(categories))
        return SearchResult(hits[:top_n], best, len(per_product), excluded, filters, sort_by, query)

    def product_evidence(self, question: str, product_ids: list[str], per_product: int = 2,
                         sections: list[str] | None = None) -> dict[str, list[tuple[Chunk, float]]]:
        """Evidence for follow-up questions about known products: rank only those products' chunks.
        If the question names an aspect (fees, eligibility, ...) that section is always included."""
        ranked = self.index.score_product_chunks(question, product_ids)
        out: dict[str, list[tuple[Chunk, float]]] = {pid: [] for pid in product_ids}
        wanted = set(sections or [])
        for chunk, s in ranked:                       # 1) sections the user explicitly asked about
            if chunk.section in wanted:
                out[chunk.product_id].append((chunk, s))
        for chunk, s in ranked:                       # 2) top up with the most similar remaining sections
            lst = out[chunk.product_id]
            if len(lst) < max(per_product, len(wanted)) and all(c.chunk_id != chunk.chunk_id for c, _ in lst):
                lst.append((chunk, s))
        return out
