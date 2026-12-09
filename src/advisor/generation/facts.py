"""Structured key facts per product, formatted the same way for the LLM evidence, the templates and the
comparison table. Using one formatter everywhere makes numeric grounding checks reliable.

Owner: Nikitha Raj (2024ac05644)
"""

from __future__ import annotations

from advisor.memory.extractor import CATEGORY_LABELS, DEPOSIT_CATEGORIES, LOAN_CATEGORIES
from advisor.retrieval.search import effective_rate, is_senior


def money(v: float | int | None) -> str:
    # Amounts are written as "<n> rupees". The validator's FIG_RE treats "rupees" as a money unit, so every
    # amount formatted here is covered by the numeric-grounding check.
    if v is None:
        return "n/a"
    return f"{v:,.0f} rupees"


def months(v: int | None) -> str:
    if v is None:
        return "n/a"
    if v % 12 == 0 and v >= 12:
        y = v // 12
        return f"{y} year" + ("s" if y > 1 else "")
    return f"{v} month" + ("s" if v != 1 else "")


def age_range(p: dict) -> str:
    lo, hi = p.get("min_age"), p.get("max_age")
    if lo and hi:
        return f"{lo} to {hi} years"
    if lo:
        return f"{lo} years and above"
    return "n/a"


def key_facts(p: dict, profile: dict | None = None) -> dict[str, str]:
    """Ordered label -> value facts that matter for the product's category."""
    profile = profile or {}
    cat = p["category"]
    f: dict[str, str] = {}
    if cat == "savings_account":
        f["Interest"] = f"{p['rate_pct']:.2f}% p.a."
        f["Minimum balance"] = "none (zero balance)" if not p.get("min_balance_inr") else money(p["min_balance_inr"])
        if p.get("min_monthly_income_inr"):
            f["Minimum monthly income"] = money(p["min_monthly_income_inr"])
        f["Age"] = age_range(p)
    elif cat in ("fixed_deposit", "recurring_deposit"):
        f["Interest (general)"] = f"{p['rate_pct']:.2f}% p.a."
        if p.get("senior_rate_pct") is not None:
            f["Interest (senior citizen)"] = f"{p['senior_rate_pct']:.2f}% p.a."
        f["Tenure"] = f"{months(p.get('tenure_min_months'))} to {months(p.get('tenure_max_months'))}"
        f["Minimum " + ("instalment" if cat == "recurring_deposit" else "deposit")] = money(p.get("min_amount_inr"))
        f["Age"] = age_range(p)
    elif cat == "credit_card":
        f["Annual fee"] = "none (lifetime free)" if not p.get("annual_fee_inr") else money(p["annual_fee_inr"])
        f["Joining fee"] = "none" if not p.get("joining_fee_inr") else money(p["joining_fee_inr"])
        f["Minimum monthly income"] = "no income proof needed" if not p.get("min_monthly_income_inr") else money(p["min_monthly_income_inr"])
        f["Age"] = age_range(p)
    elif cat in LOAN_CATEGORIES:
        f["Interest from"] = f"{p['rate_pct']:.2f}% p.a."
        f["Amount"] = f"{money(p.get('min_amount_inr'))} to {money(p.get('max_amount_inr'))}"
        f["Tenure"] = f"{months(p.get('tenure_min_months'))} to {months(p.get('tenure_max_months'))}"
        if p.get("min_monthly_income_inr"):
            f["Minimum monthly income"] = money(p["min_monthly_income_inr"])
        f["Age"] = age_range(p)
    if cat in DEPOSIT_CATEGORIES and is_senior(profile) and p.get("senior_rate_pct") is not None:
        f["Rate that applies to you"] = f"{effective_rate(p, profile):.2f}% p.a. (senior citizen)"
    return f


def headline(p: dict) -> str:
    return f"{p['name']} ({p['bank']}, {CATEGORY_LABELS[p['category']]})"


def eligibility_check(p: dict, profile: dict) -> list[str]:
    """Deterministic eligibility statements against the remembered profile (never a loan approval)."""
    out = []
    income = profile.get("monthly_income_inr")
    need = p.get("min_monthly_income_inr") or 0
    if income is not None:
        if need and income < need:
            out.append(f"Your stated monthly income of {money(income)} is below the minimum of {money(need)}.")
        elif need:
            out.append(f"Your stated monthly income of {money(income)} meets the minimum of {money(need)}.")
        else:
            out.append("There is no minimum income requirement.")
    age = profile.get("age")
    if age is not None:
        lo, hi = p.get("min_age"), p.get("max_age")
        if (lo and age < lo) or (hi and age > hi):
            out.append(f"Your age ({age}) is outside the allowed range of {age_range(p)}.")
        else:
            out.append(f"Your age ({age}) is within the allowed range of {age_range(p)}.")
    if not out:
        out.append("I don't know your income or age yet, so I can only quote the stated conditions.")
    return out
