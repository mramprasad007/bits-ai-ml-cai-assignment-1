"""L5 memory write path: rule-based extraction of user criteria from a single utterance.

Rules instead of an LLM are used deliberately: extraction decides *what is remembered* and *which products are
filtered out*, so it must be deterministic, testable and explainable (and it works without an API key). The LLM
is only used for wording the answer.

Owner: Lanjewar Ruchika Murlidhar (2025ab05091)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

CATEGORY_LABELS = {
    "savings_account": "savings account",
    "fixed_deposit": "fixed deposit",
    "recurring_deposit": "recurring deposit",
    "credit_card": "credit card",
    "personal_loan": "personal loan",
    "home_loan": "home loan",
    "car_loan": "car loan",
    "education_loan": "education loan",
}
DEPOSIT_CATEGORIES = {"savings_account", "fixed_deposit", "recurring_deposit"}
LOAN_CATEGORIES = {"personal_loan", "home_loan", "car_loan", "education_loan"}

# Generic words that name a product family but not a specific category ("do you have any loans for ...").
FAMILY_PATTERNS: dict[str, tuple[str, set[str]]] = {
    "loan": (r"\bloans?\b|\bborrow", {"personal_loan", "home_loan", "car_loan", "education_loan"}),
    "deposit": (r"\bdeposits?\b", {"fixed_deposit", "recurring_deposit"}),
    "account": (r"\baccounts?\b", {"savings_account"}),
}


def product_family(text: str) -> tuple[str, set[str]] | None:
    t = text.lower()
    for name, (pattern, cats) in FAMILY_PATTERNS.items():
        if re.search(pattern, t):
            return name, cats
    return None


# Order matters: more specific patterns first.
CATEGORY_PATTERNS: list[tuple[str, str]] = [
    ("recurring_deposit", r"\brecurring deposits?\b|\brds?\b|monthly (?:saving|deposit) scheme"),
    ("fixed_deposit", r"\bfixed deposits?\b|\bfds?\b|\bterm deposits?\b|tax[- ]?sav(?:er|ing) (?:fd|deposit)|\bshort[- ]term deposits?\b"),
    ("education_loan", r"\beducation loans?\b|\bstudent loans?\b|\bstudy loans?\b|\bskill (?:development )?loans?\b|loan for (?:my )?(?:studies|higher studies|a course|masters|mba)"),
    ("home_loan", r"\bhome loans?\b|\bhousing loans?\b|\bmortgages?\b|\bhouse loans?\b|loan (?:to|for) (?:buy|purchase) (?:a )?(?:house|home|flat|apartment)|balance transfer"),
    ("car_loan", r"\bcar loans?\b|\bauto loans?\b|\bvehicle loans?\b|loan (?:to|for) (?:buy|purchase) (?:a )?(?:new |used )?car|\bused car\b"),
    ("personal_loan", r"\bpersonal loans?\b|\binstant loans?\b|\b(?:loan|borrow)\b.{0,30}\b(?:wedding|marriage|medical|vacation|renovation)\b"),
    ("credit_card", r"\bcredit cards?\b|\b(?:travel|cashback|cash back|fuel|rewards?|shopping|secured|student|lifetime free|premium) cards?\b|\bfirst card\b|\bcards?\b"),
    ("savings_account", r"\bsavings? accounts?\b|\bsalary accounts?\b|\bzero[- ]balance accounts?\b|\bbank accounts?\b|\bdigital accounts?\b"),
]

PREFERENCE_PATTERNS: dict[str, str] = {
    "travel": r"\btravel|\btrips?\b|\bflights?\b|\bflyer|\bfly\b|\bholidays?\b",
    "lounge": r"\blounges?\b",
    "cashback": r"cash ?back",
    "online_shopping": r"online shopping|shop(?:ping)? online|e-?commerce|\bonline (?:purchases|spends?)",
    "fuel": r"\bfuel\b|\bpetrol\b|\bdiesel\b",
    "dining": r"\bdining\b|\brestaurants?\b|\beating out\b",
    "groceries": r"\bgrocer(?:y|ies)\b",
    "digital": r"\bdigital\b|\bmobile[- ]only\b|\bvideo kyc\b|open (?:it )?online|\bin the app\b|\bpaperless\b",
    "tax_saving": r"tax[- ]?sav|\b80c\b|save tax",
    "monthly_payout": r"monthly (?:interest|payout|income)|regular income",
    "credit_builder": r"credit (?:history|score)|first (?:credit )?card|no income proof|\bstudent\b",
    "no_collateral": r"(?:no|without|collateral[- ]free) collateral|collateral[- ]free|no guarantor",
    "women_concession": r"\bwom[ae]n\b|\bfemale\b|\bmy wife\b",
    "study_abroad": r"\babroad\b|\boverseas\b",
    "used_car": r"\bused car|second[- ]hand car|pre-?owned",
    "new_car": r"\bnew car\b",
    "balance_transfer": r"balance transfer|transfer (?:my )?(?:existing )?(?:home )?loan",
    "low_forex": r"\bforex\b|foreign currency|international (?:spends?|transactions?)",
    "liquidity": r"\bliquidity\b|withdraw (?:any ?time|early)|partial withdrawal|\bflexib",
    "short_term": r"short[- ]term|few (?:weeks|months)",
    "senior": r"senior citizens?|\bretired\b|\bpensioner\b",
    "premium": r"\bpremium\b|\brelationship manager\b",
    "dining_movies": r"\bmovies?\b",
}

SORT_PATTERNS: list[tuple[str, str]] = [
    ("rate_desc", r"highest (?:interest|rate|return)s?|best (?:interest )?rates?|maximum (?:interest|returns?)|most interest|pays? (?:the )?(?:highest|most|more)|higher interest"),
    ("rate_asc", r"lowest (?:interest|rate|emi)s?|cheapest loans?|lowest[- ]cost loan|least interest"),
    ("fee_asc", r"lowest (?:annual )?fees?|cheapest cards?|least expensive card"),
]

FORGET_KEYWORDS: dict[str, list[str]] = {
    r"income|salary|earn": ["monthly_income_inr"],
    r"\bage\b|how old|senior": ["age", "senior_citizen"],
    r"\bfee": ["max_annual_fee_inr"],
    r"balance": ["max_min_balance_inr"],
    r"rate|interest": ["min_rate_pct", "max_rate_pct"],
    r"tenure|duration|period": ["tenure_months"],
    r"amount": ["amount_inr"],
    r"preferences?|interests|likes": ["preferences"],
    r"category|product type|what i(?:'m| am) looking for": ["category"],
}

_NUM = r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|lakhs?|lacs?|l|lpa|crores?|cr)?\b"


def parse_amount(number: str, unit: str | None) -> float:
    value = float(number.replace(",", ""))
    unit = (unit or "").lower()
    if unit in ("k", "thousand"):
        value *= 1_000
    elif unit in ("lakh", "lakhs", "lac", "lacs", "l", "lpa"):
        value *= 100_000
    elif unit in ("crore", "crores", "cr"):
        value *= 10_000_000
    return value


@dataclass
class Extraction:
    updates: dict[str, Any] = field(default_factory=dict)   # slots to write into long-term memory
    forget: list[str] = field(default_factory=list)          # slots the user asked us to forget
    forget_all: bool = False
    sort_by: str | None = None                               # per-turn ranking request (not persisted)

    @property
    def empty(self) -> bool:
        return not (self.updates or self.forget or self.forget_all or self.sort_by)


def _income(text: str) -> float | None:
    patterns = [
        rf"(?:earn|earning|salary|income|take[- ]home|make|making|paid|get paid)\D{{0,25}}?{_NUM}\s*(per month|a month|monthly|/month|pm|p\.m\.|per annum|a year|per year|annually|yearly|annual|p\.a\.|pa|lpa)?",
        rf"{_NUM}\s*(per month|a month|monthly|/month|pm|per annum|a year|per year|annually|lpa)\s*(?:salary|income|take[- ]home)?",
    ]
    for p in patterns:
        m = re.search(p, text)
        if not m:
            continue
        number, unit, period = m.group(1), m.group(2), (m.group(3) or "")
        # the second pattern only counts when the sentence talks about income at all
        if p is patterns[1] and not re.search(r"earn|salary|income|take[- ]home|make|paid", text):
            continue
        value = parse_amount(number, unit)
        yearly = (unit or "").lower() == "lpa" or any(w in period for w in ("annum", "year", "annual", "lpa", "pa"))
        if yearly:
            value /= 12
        if value < 1000:  # "I earn 5" etc. is not a usable income
            continue
        return round(value)
    return None


def _age(text: str) -> int | None:
    m = re.search(r"\b(?:i am|i'm|im|age(?:d)?|aged)\s*(?:is\s*)?(\d{2})\b(?!\s*(?:k|lakh|%|percent|months?))", text)
    if not m:
        m = re.search(r"\b(\d{2})\s*(?:years?|yrs?)[- ]old\b", text)
    if m:
        age = int(m.group(1))
        if 10 <= age <= 100:
            return age
    return None


def extract(text: str) -> Extraction:
    """Extract memory updates from one (already normalised) utterance."""
    t = text.lower()
    ex = Extraction()

    # ---- forget / reset commands are handled first and suppress other updates on the same slots
    if re.search(r"\b(forget|clear|erase|delete|remove|reset)\b.*\b(everything|all|my data|my details|my profile)\b|\bstart over\b|\bstart again\b", t):
        ex.forget_all = True
        return ex
    if re.search(r"\b(forget|clear|erase|delete|remove|ignore|drop)\b", t):
        for pattern, keys in FORGET_KEYWORDS.items():
            if re.search(pattern, t):
                ex.forget.extend(keys)
        if ex.forget:
            return ex

    # ---- category
    for cat, pattern in CATEGORY_PATTERNS:
        if re.search(pattern, t):
            # "debit card" inside a savings question must not turn into a credit card search
            if cat == "credit_card" and re.search(r"debit card", t) and not re.search(r"credit card", t):
                continue
            ex.updates["category"] = cat
            break

    # ---- income
    income = _income(t)
    if income:
        ex.updates["monthly_income_inr"] = income

    # ---- age / senior citizen
    age = _age(t)
    if age:
        ex.updates["age"] = age
        ex.updates["senior_citizen"] = age >= 60
    elif re.search(r"\bsenior citizens?\b|\bi am retired\b|\bi'm retired\b|\bpensioner\b", t):
        ex.updates["senior_citizen"] = True

    # ---- annual fee limit
    if re.search(r"(?:no|zero|without (?:an? )?|nil) annual fees?|lifetime free|\bno fees?\b|free (?:credit )?card|no joining or annual fee", t):
        ex.updates["max_annual_fee_inr"] = 0
    else:
        m = re.search(rf"(?:annual )?fees?\s*(?:of\s*)?(?:under|below|less than|upto|up to|max(?:imum)?|within|not more than|<=?)\s*{_NUM}", t) or \
            re.search(rf"(?:under|below|less than|upto|up to|max(?:imum)?)\s*{_NUM}\s*(?:rupees\s*)?(?:as |in )?(?:annual )?fees?", t)
        if m:
            ex.updates["max_annual_fee_inr"] = round(parse_amount(m.group(1), m.group(2)))

    # ---- minimum balance limit
    if re.search(r"zero[- ]balance|no (?:minimum |min\.? )?balance|without (?:a |any )?(?:minimum |min\.? )?balance|(?:don'?t|do not|can'?t|cannot|won'?t) (?:want to )?(?:maintain|keep)\s+(?:a |any )?(?:minimum |min\.? )?balance", t):
        ex.updates["max_min_balance_inr"] = 0
    else:
        m = re.search(rf"(?:minimum |min\.? |average )?balance\s*(?:requirement\s*)?(?:of\s*)?(?:under|below|less than|upto|up to|max(?:imum)?|within)\s*{_NUM}", t)
        if m:
            ex.updates["max_min_balance_inr"] = round(parse_amount(m.group(1), m.group(2)))

    # ---- interest rate limits
    m = re.search(r"(?:at least|minimum(?: of)?|above|more than|over|>=?)\s*(\d+(?:\.\d+)?)\s*(?:%|percent)", t)
    if m:
        ex.updates["min_rate_pct"] = float(m.group(1))
    m = re.search(r"(?:below|under|less than|at most|maximum(?: of)?|not more than|<=?)\s*(\d+(?:\.\d+)?)\s*(?:%|percent)", t)
    if m:
        ex.updates["max_rate_pct"] = float(m.group(1))

    # ---- tenure (never confuse with age: "24 years old")
    m = re.search(r"\b(\d{1,3})[- ]?(months?|years?|yrs?)\b(?![- ]old)", t)
    if m and not re.search(r"(?:employment|experience|working|job)", t[m.end():m.end() + 25]):
        n = int(m.group(1))
        months = n if m.group(2).startswith("month") else n * 12
        if 1 <= months <= 360:
            ex.updates["tenure_months"] = months
    elif re.search(r"\bfor (?:a|one) year\b", t):
        ex.updates["tenure_months"] = 12

    # ---- requested amount (loan / deposit size), not the income
    m = re.search(rf"(?:loan of|borrow|need|deposit|invest|put|park|loan amount(?: of)?|amount of)\s*(?:about|around|nearly)?\s*{_NUM}", t)
    if m and not re.search(r"earn|salary|income", t[max(0, m.start() - 15):m.start()]):
        amount = parse_amount(m.group(1), m.group(2))
        if amount >= 1000 and amount != income:
            ex.updates["amount_inr"] = round(amount)

    # ---- soft preferences (accumulated as a set)
    prefs = [tag for tag, pattern in PREFERENCE_PATTERNS.items() if re.search(pattern, t)]
    if "dining_movies" in prefs:
        prefs[prefs.index("dining_movies")] = "movies"
    if prefs:
        ex.updates["preferences"] = sorted(set(prefs))

    # ---- ranking request (per turn)
    for sort_key, pattern in SORT_PATTERNS:
        if re.search(pattern, t):
            ex.sort_by = sort_key
            break

    return ex


def describe_profile(profile: dict[str, Any]) -> str:
    """Human-readable one-line summary of the remembered criteria (used in prompts and replies)."""
    if not profile:
        return "nothing yet"
    parts = []
    if "category" in profile:
        parts.append(f"looking for: {CATEGORY_LABELS.get(profile['category'], profile['category'])}")
    if "monthly_income_inr" in profile:
        parts.append(f"monthly income: {profile['monthly_income_inr']:,} rupees")
    if "age" in profile:
        parts.append(f"age: {profile['age']}")
    elif profile.get("senior_citizen"):
        parts.append("senior citizen")
    if "max_annual_fee_inr" in profile:
        v = profile["max_annual_fee_inr"]
        parts.append("annual fee: none" if v == 0 else f"annual fee up to {v:,} rupees")
    if "max_min_balance_inr" in profile:
        v = profile["max_min_balance_inr"]
        parts.append("minimum balance: none" if v == 0 else f"minimum balance up to {v:,} rupees")
    if "min_rate_pct" in profile:
        parts.append(f"interest at least {profile['min_rate_pct']}%")
    if "max_rate_pct" in profile:
        parts.append(f"interest at most {profile['max_rate_pct']}%")
    if "tenure_months" in profile:
        parts.append(f"tenure: {profile['tenure_months']} months")
    if "amount_inr" in profile:
        parts.append(f"amount: {profile['amount_inr']:,} rupees")
    if profile.get("preferences"):
        parts.append("preferences: " + ", ".join(p.replace("_", " ") for p in profile["preferences"]))
    return "; ".join(parts)
