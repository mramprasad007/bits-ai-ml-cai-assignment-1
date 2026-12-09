"""Deterministic response rules. Used (a) for control turns (greeting, clarification, refusal, memory display)
and (b) as the always-grounded fallback when the LLM is unavailable or its answer fails validation.

Owner: Nikitha Raj (2024ac05644)
"""

from __future__ import annotations

from advisor.generation.facts import eligibility_check, headline, key_facts, money
from advisor.generation.prompts import DISCLAIMER
from advisor.memory.extractor import CATEGORY_LABELS, describe_profile
from advisor.retrieval.ingest import Chunk
from advisor.retrieval.search import SearchResult

CATEGORY_MENU = ", ".join(CATEGORY_LABELS.values())

# recommend, detail and compare_summary are the fallback answers passed to ResponseGenerator.grounded: they cite
# every product as [ID] and end with DISCLAIMER, so they pass the same validator as LLM answers. The other
# replies (no results, low confidence, clarification, refusals, memory view, greeting, help) are returned by the
# orchestrator directly and are not validated.


def _first_sentences(text: str, n: int = 2) -> str:
    # Chunk text looks like "<name> (<bank>, <category>) - <section>: <body> Keywords: ..." (see
    # retrieval/ingest.py): drop the header and the keyword list so only the descriptive sentences are quoted.
    body = text.split(": ", 1)[-1]
    sentences = [s.strip() for s in body.replace("Keywords:", "|").split("|")[0].split(". ") if s.strip()]
    out = ". ".join(sentences[:n])
    return out if out.endswith(".") else out + "."


def recommend(result: SearchResult, profile: dict, evidence: dict[str, list[tuple[Chunk, float]]]) -> str:
    """Numbered shortlist: one line per hit with a short description, matched preferences and three key facts.

    `evidence` must be the same dict that is passed to the validator, otherwise quoted figures can look
    ungrounded (see docs/CHALLENGES.md).
    """
    lines = []
    crit = describe_profile(profile)
    lines.append(f"Based on what you've told me ({crit}), these products from the catalogue match best:")
    for i, h in enumerate(result.hits, 1):
        p = h.product
        # describe the product with its best-matching overview/features chunk, not e.g. its eligibility text
        desc = next((c.text for c, _ in evidence[p["id"]] if c.section in ("overview", "features")), p["sections"]["overview"])
        facts = key_facts(p, profile)
        fact_txt = "; ".join(f"{k}: {v}" for k, v in list(facts.items())[:3])
        why = f" Matches your preference for {', '.join(x.replace('_', ' ') for x in h.matched_preferences)}." if h.matched_preferences else ""
        lines.append(f"{i}. {headline(p)} [{p['id']}] - {_first_sentences(desc)}{why} ({fact_txt})")
    if result.excluded:
        # one product can fail several filters, so count distinct ids rather than summing the reason lists
        n = len({pid for ids in result.excluded.values() for pid in ids})
        reasons = "; ".join(f"{reason}: {', '.join(ids)}" for reason, ids in result.excluded.items())
        lines.append(f"I left out {n} other product(s) because of your criteria ({reasons}).")
    lines.append('You can ask "compare the first two", "what are the fees of the second one?" or add more criteria.')
    lines.append(DISCLAIMER)
    return "\n".join(lines)


def detail(products: list[dict], evidence: dict[str, list[tuple[Chunk, float]]], profile: dict,
           include_eligibility: bool) -> str:
    """Quote the retrieved sections of each referenced product, plus personal eligibility lines when asked."""
    lines = []
    for p in products:
        lines.append(f"{headline(p)} [{p['id']}]:")
        for chunk, _ in evidence.get(p["id"], []):
            lines.append(f"- {chunk.section.capitalize()}: {chunk.text.split(': ', 1)[-1].split(' Keywords:')[0]}")
        if include_eligibility:
            for s in eligibility_check(p, profile):
                lines.append(f"- Your eligibility: {s}")
    lines.append(DISCLAIMER)
    return "\n".join(lines)


def compare_table(products: list[dict], profile: dict) -> str:
    """Markdown table with one column per product. Rows are the union of every product's key-fact labels, in
    first-seen order, so products from different categories still line up ("-" where a fact does not apply)."""
    facts = [key_facts(p, profile) for p in products]
    labels: list[str] = []
    for f in facts:
        for k in f:
            if k not in labels:
                labels.append(k)
    header = "| | " + " | ".join(f"{p['name']} [{p['id']}]" for p in products) + " |"
    sep = "|---|" + "---|" * len(products)
    rows = [f"| {lab} | " + " | ".join(f.get(lab, "-") for f in facts) + " |" for lab in labels]
    rows.append("| Bank | " + " | ".join(p["bank"] for p in products) + " |")
    return "\n".join([header, sep, *rows])


def compare_summary(products: list[dict], profile: dict) -> str:
    """Short bullet summary shown under the comparison table. The headline difference depends on the category
    family: fees and income for cards, the user's effective rate for savings and deposits, the starting rate
    for loans."""
    lines = ["Key differences:"]
    cats = {p["category"] for p in products}
    if len(cats) > 1:
        lines.append("- These products are from different categories, so they serve different purposes: "
                     + "; ".join(f"[{p['id']}] is a {CATEGORY_LABELS[p['category']]}" for p in products) + ".")
    if cats <= {"credit_card"}:
        cheapest = min(products, key=lambda p: p.get("annual_fee_inr") or 0)
        lines.append(f"- Lowest annual fee: [{cheapest['id']}] ({key_facts(cheapest)['Annual fee']}).")
        easiest = min(products, key=lambda p: p.get("min_monthly_income_inr") or 0)
        lines.append(f"- Lowest income requirement: [{easiest['id']}] ({key_facts(easiest)['Minimum monthly income']}).")
    elif cats <= {"savings_account", "fixed_deposit", "recurring_deposit"}:
        from advisor.retrieval.search import effective_rate
        top = max(products, key=lambda p: effective_rate(p, profile) or 0)
        lines.append(f"- Highest interest for you: [{top['id']}] ({effective_rate(top, profile):.2f}% p.a.).")
    else:
        low = min(products, key=lambda p: p.get("rate_pct") or 1e9)
        lines.append(f"- Lowest starting interest: [{low['id']}] ({low['rate_pct']:.2f}% p.a.).")
    # personal eligibility lines only when the user has told us their income or age
    for p in products:
        verdict = eligibility_check(p, profile) if profile.get("monthly_income_inr") or profile.get("age") else []
        if verdict:
            lines.append(f"- [{p['id']}]: " + " ".join(verdict))
    lines.append(DISCLAIMER)
    return "\n".join(lines)


def no_results(result: SearchResult, profile: dict) -> str:
    """Nothing to recommend. If products matched but every one failed a filter, say why and suggest relaxing a
    criterion; otherwise say the catalogue has no such product."""
    cat =CATEGORY_LABELS.get(result.applied_filters.get("category", ""), "product")  # "a, b" for families -> "product"
    if result.excluded:
        reasons = "; ".join(f"{len(ids)} {reason} ({', '.join(ids)})" for reason, ids in result.excluded.items())
        return (f"I found {result.candidates} {cat}(s) in the catalogue, but none meets all of your criteria "
                f"({describe_profile(profile)}). Excluded: {reasons}. "
                "You could relax one criterion, for example say \"forget the fee limit\".\n" + DISCLAIMER)
    return (f"I couldn't find a {cat} in the catalogue that matches that request. "
            f"The catalogue covers: {CATEGORY_MENU}.\n" + DISCLAIMER)


def low_confidence(best: float) -> str:
    # Shown when the best retrieval similarity is below the configured threshold: refuse rather than guess.
    return ("I couldn't find anything in the product catalogue that answers that reliably "
            f"(best match similarity {best:.2f} is below my confidence threshold), so I won't guess. "
            f"I can help with: {CATEGORY_MENU}.")


def clarify_category(profile: dict) -> str:
    known = describe_profile(profile)
    prefix = f"Noted ({known}). " if profile else ""
    return (f"{prefix}Which type of product are you looking for? I can help with: {CATEGORY_MENU}. "
            "You can also tell me your monthly income, age or limits such as \"no annual fee\" and I'll remember them.")


def clarify_reference(error: str) -> str:
    return f"{error} You can refer to products by their position (\"the second one\") or by id, e.g. CC-03."


def out_of_scope(kind: str) -> str:
    # Each refusal says what the assistant can't do and then what it can do instead.
    msgs = {
        "investment_advice": "I can't give personalised investment advice (for example stocks, mutual funds or "
                             "crypto, or how to allocate your money). I can explain and compare the deposit, card "
                             "and loan products in my catalogue, such as fixed or recurring deposits.",
        "approval": "I can't predict or guarantee approval; the bank decides that after its own checks. I can show "
                    "you the stated eligibility conditions of a product and compare them with what you've told me.",
        "account_action": "I can't access accounts or perform transactions (balances, transfers, blocking cards). "
                          "Please use your bank's official app or helpline for that. I only provide product information.",
        "off_topic": f"I'm a banking product information assistant, so I can't help with that. I can help with: {CATEGORY_MENU}.",
    }
    return msgs[kind]


def memory_view(profile: dict, shortlist: list[str], products: dict[str, dict], returning: bool) -> str:
    """Answer to "what do you remember?": the stored criteria (long-term memory) and the last shortlist
    (working memory), with a hint on how to change them."""
    if not profile and not shortlist:
        return "I don't have anything remembered for this session yet."
    lines = ["Here is what I remember" + (" from our earlier conversation" if returning else "") + ":"]
    lines.append(f"- Criteria: {describe_profile(profile)}")
    if shortlist:
        lines.append("- Last options I showed you: " + ", ".join(f"{i}. {products[p]['name']} [{p}]" for i, p in enumerate(shortlist, 1)))
    lines.append('Say "forget my income" (or any criterion) or "start over" to change this.')
    return "\n".join(lines)


def forgot(changes: list[dict], profile: dict) -> str:
    if not changes:
        return "I didn't have that stored, so there was nothing to forget. " + f"Currently remembered: {describe_profile(profile)}."
    keys = ", ".join(c["key"] for c in changes)
    return f"Done - I've forgotten: {keys}. Currently remembered: {describe_profile(profile)}."


def reset_done() -> str:
    return "Okay, I've cleared everything I remembered for this session. What are you looking for?"


def greeting(returning: bool, profile: dict) -> str:
    if returning and profile:
        return (f"Welcome back! I still remember your criteria ({describe_profile(profile)}). "
                "What would you like to look at?")
    return ("Hello! I'm the Banking Product Information Advisor. I can find, explain and compare savings accounts, "
            "deposits, credit cards and loans from our catalogue, and I'll remember your criteria as we talk. "
            "What are you looking for?")


def help_text() -> str:
    return ("Try: \"I want a credit card with lounge access\", \"my income is 60,000 a month\", \"compare the first two\", "
            "\"what are the fees of the second one?\", \"what do you remember?\", \"forget my income\", \"start over\".")


def pii_warning(kinds: list[str]) -> str:
    # `kinds` are the labels from preprocess.PII_PATTERNS; the values were already redacted before this point.
    return (f"Please don't share sensitive details here ({', '.join(kinds)}). I've removed them from your message and "
            "didn't store them. I never need account, card, PAN or Aadhaar numbers to explain products.")


def money_fmt(v) -> str:  # re-export for callers that only import templates
    return money(v)
