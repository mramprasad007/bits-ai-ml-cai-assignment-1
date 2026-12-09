"""Owner: Nikitha Raj (2024ac05644) - prompts, output validation, LLM fallback.

Sections:
  * validator basics       - accepts a grounded answer; rejects invented products / figures, missing citations,
                             policy violations; treats lakh and comma forms of a number as equal
  * prompt                 - system rules, evidence and remembered criteria all reach the model
  * generator              - LLM answer used when valid; template used when the LLM hallucinates or is down
  * regressions            - real qwen2.5:3b answers that were wrong, each pinned as a test

`searcher` and `products` are fixtures from conftest.py (the real catalogue and index), so evidence is built the
same way as at runtime.
"""

from advisor.generation.generator import ResponseGenerator
from advisor.generation.llm import LLMError, LLMReply
from advisor.generation.prompts import DISCLAIMER, build_messages, evidence_block
from advisor.generation.validator import validate


class StubLLM:
    """Deterministic stand-in for the LLM so the accept / reject / failure branches can be executed offline."""

    def __init__(self, text=None, error=None):
        self.text, self.error, self.enabled, self.calls = text, error, True, 0

    def chat(self, messages):
        self.calls += 1
        if self.error:
            raise LLMError(self.error)
        return LLMReply(self.text, "stub", 1.0, 10, 10)


def _evidence(searcher, products, ids):
    # product dicts + their "fees" section as evidence: enough to check fee figures like CC-03's 2,999 rupees
    return [products[i] for i in ids], searcher.product_evidence("fees", ids, sections=["fees"])


# ---- validator basics

def test_validator_accepts_grounded_answer(searcher, products):
    prods, ev = _evidence(searcher, products, ["CC-03"])
    text = "The Meridian Voyager card [CC-03] has an annual fee of 2,999 rupees and a 2% forex markup."
    v = validate(text, ["CC-03"], evidence_block(prods, ev, {}))
    assert v.ok and v.checks["disclaimer"] is False and v.text.endswith(DISCLAIMER)   # repaired, not failed


def test_validator_rejects_hallucinated_product_and_number(searcher, products):
    # CC-09 is not in the evidence (or the catalogue), and 1,499 is not CC-03's fee
    prods, ev = _evidence(searcher, products, ["CC-03"])
    v = validate("Try [CC-09], fee only 1,499 rupees.", ["CC-03"], evidence_block(prods, ev, {}))
    assert not v.ok
    assert not v.checks["citation_valid"] and not v.checks["numbers_grounded"]


def test_validator_rejects_missing_citation_and_policy_violations(searcher, products):
    prods, ev = _evidence(searcher, products, ["CC-03"])
    assert not validate("It costs 2,999 rupees.", ["CC-03"], evidence_block(prods, ev, {})).checks["citation_present"]
    v = validate("[CC-03] You will definitely get approved.", ["CC-03"], evidence_block(prods, ev, {}))
    assert not v.checks["policy"]


def test_lakh_and_comma_forms_are_equivalent():
    # plain-string evidence is enough here: allowed_numbers only looks at the digits
    v =validate("[FD-02] allows up to 1.5 lakh rupees, i.e. 150,000 rupees.", ["FD-02"],
                 "[FD-02] ... maximum of 1.5 lakh rupees ... Minimum deposit: 1,000 rupees")
    assert v.checks["numbers_grounded"]


# ---- prompt

def test_prompt_contains_rules_evidence_and_memory(searcher, products):
    prods, ev = _evidence(searcher, products, ["CC-03"])
    msgs = build_messages("detail", "fees?", prods, ev, {"monthly_income_inr": 80000}, "monthly income: 80,000 rupees", [])
    assert msgs[0]["role"] == "system" and "Use ONLY the facts" in msgs[0]["content"]
    assert "[CC-03]" in msgs[1]["content"] and "80,000" in msgs[1]["content"] and "§fees" in msgs[1]["content"]


# ---- generator: one test per branch of ResponseGenerator.grounded (accept / reject / LLM error)

def test_generator_uses_valid_llm_answer(searcher, products):
    prods, ev = _evidence(searcher, products, ["CC-03"])
    g = ResponseGenerator(StubLLM(f"[CC-03] charges 2,999 rupees a year.\n{DISCLAIMER}"))
    r = g.grounded("detail", "fees?", prods, ev, {}, [], "TEMPLATE [CC-03]")
    assert r.generator == "llm" and r.validation.ok


def test_generator_falls_back_when_llm_hallucinates(searcher, products):
    prods, ev = _evidence(searcher, products, ["CC-03"])
    g = ResponseGenerator(StubLLM("[CC-03] has no annual fee and 0% interest forever."))
    r = g.grounded("detail", "fees?", prods, ev, {}, [], "TEMPLATE [CC-03] 2,999 rupees")
    assert r.generator == "template" and "rejected by validator" in r.fallback_reason
    assert r.rejected_llm_text.startswith("[CC-03] has no annual fee")


def test_generator_falls_back_when_llm_is_down(searcher, products):
    prods, ev = _evidence(searcher, products, ["CC-03"])
    g = ResponseGenerator(StubLLM(error="APITimeoutError: timed out"))
    r = g.grounded("detail", "fees?", prods, ev, {}, [], "TEMPLATE [CC-03]")
    assert r.generator == "template" and "LLM unavailable" in r.fallback_reason


# ---- regression: real qwen2.5:3b answers that passed the first four checks but were factually wrong (2026-12-04)
def _names(products):
    return {pid: p["name"] for pid, p in products.items()}


def test_rejects_recommended_product_called_excluded(searcher, products):
    # SAV-03 is in the evidence (it passed the filters) but the answer lists it under "Excluded:"
    ids =["SAV-04", "SAV-03", "SAV-01"]
    ev = searcher.product_evidence("interest", ids, per_product=2)
    text = ("- Kestrel Digital Savings Account [SAV-04]: Pays a higher interest rate of 4.00% p.a.\n"
            "- Meridian Basic Savings Account [SAV-01]: Pays a lower interest rate of 2.75% p.a.\n\nExcluded:\n"
            "- Meridian Salary Account [SAV-03]: Requires a minimum monthly income of 25,000 rupees which does not fit "
            "your criteria of having a monthly income of 35,000 rupees.")
    v = validate(text, ids, evidence_block([products[i] for i in ids], ev, {}), [35000], task="recommend",
                 catalogue_names=_names(products))
    assert not v.ok and not v.checks["consistent"] and "SAV-03" in v.issues[-1]


def test_rejects_uncited_name_called_excluded(searcher, products):
    # the excluded product is named but not cited, so only the name match can catch it
    ids =["FD-04", "FD-01", "FD-03"]
    ev = searcher.product_evidence("interest", ids, per_product=2)
    text = ("[FD-04] Kestrel Senior Citizen Plus Fixed Deposit - 7.60% p.a.\n[FD-01] Meridian Regular Fixed Deposit - 7.30% p.a.\n"
            "Kestrel Flexi Sweep Fixed Deposit was excluded as it does not offer the tenure you're looking for.")
    v = validate(text, ids, evidence_block([products[i] for i in ids], ev, {"age": 62}), [62, 12], task="recommend",
                 catalogue_names=_names(products))
    assert not v.checks["consistent"]


def test_rejects_product_named_outside_evidence(searcher, products):
    ids = ["CC-03", "CC-07"]
    ev = searcher.product_evidence("lounge", ids, per_product=2)
    text = "[CC-03] has lounge access, and so does the Kestrel Elite Travel card."
    v = validate(text, ids, evidence_block([products[i] for i in ids], ev, {}), catalogue_names=_names(products))
    assert not v.checks["names_in_evidence"] and "CC-05" in v.issues[-1]


def test_legitimate_exclusion_note_and_longer_names_pass(searcher, products):
    # guards against false positives: "Kestrel Home Loan Balance Transfer" must not count as a mention of the
    # shorter "Kestrel Home Loan", and an exclusion note that names no evidence product is fine
    ids =["HL-03"]
    ev = searcher.product_evidence("rate", ids, per_product=2)
    text = ("[HL-03] Kestrel Home Loan Balance Transfer starts at 8.35% p.a. "
            "Two other loans were excluded because they need a higher income.")
    v = validate(text, ids, evidence_block([products[i] for i in ids], ev, {}), task="recommend",
                 catalogue_names=_names(products))
    assert v.ok, v.issues


def _check(searcher, products, ids, text, task="recommend", user=None):
    # passes the full catalogue, which turns on the comparisons_true check
    ev =searcher.product_evidence("fees features", ids, per_product=3)
    return validate(text, ids, evidence_block([products[i] for i in ids], ev, {}), user or [], task=task,
                    catalogue=products)


def test_rejects_shown_product_listed_under_excluded_header(searcher, products):
    # real UC2 answer: the "Excluded:" header and the product are on different lines
    text = ("- [SAV-04] Kestrel Digital Savings Account fits your criteria as it has no minimum balance requirement.\n"
            "- [SAV-01] Meridian Basic Savings Account also fits your criteria with its zero minimum balance feature.\n\n"
            "Excluded:\n- Meridian Salary Account requires a minimum monthly income of 25,000 rupees.")
    v = _check(searcher, products, ["SAV-04", "SAV-01", "SAV-03"], text, user=[35000])
    assert not v.checks["consistent"] and "SAV-03" in " ".join(v.issues)


def test_rejects_false_higher_fee_claim(searcher, products):
    # real UC3 answer: CC-02 (499) does NOT have a higher annual fee than CC-08 (750)
    text = ("Kestrel Shopper Cashback Credit Card [CC-08] fits your criteria. "
            "Meridian Cashback Credit Card [CC-02] also meets these criteria but has a higher annual fee.")
    v = _check(searcher, products, ["CC-08", "CC-02"], text)
    assert not v.checks["comparisons_true"] and "CC-02" in v.issues[-1]


def test_true_comparisons_pass_in_either_word_order(searcher, products):
    ids = ["CC-08", "CC-02"]
    assert _check(searcher, products, ids, "[CC-08] has a higher annual fee than [CC-02].", "compare").ok
    assert _check(searcher, products, ids, "Compared to [CC-08], [CC-02] has a lower annual fee.", "compare").ok
    assert not _check(searcher, products, ids, "[CC-08] has a lower minimum income requirement than [CC-02].", "compare").ok


def test_comparison_to_something_outside_the_answer_is_not_checked(searcher, products):
    # catalogue wording for SAV-06; SAV-04 has the same 4.00% rate, but the claim is about "the regular savings account"
    text = ("[SAV-06] has doorstep banking and a higher interest rate than the regular savings account. "
            "[SAV-04] opens through video KYC.")
    assert _check(searcher, products, ["SAV-06", "SAV-04"], text).checks["comparisons_true"]


def test_rejects_answers_that_echo_the_prompt(searcher, products):
    # real accepted answers (UC2, UC6) that ended with prompt instructions / labels
    base = "[SAV-04] pays 4.00% p.a. with no minimum balance."
    for leak in ("You may say this, but do not name or cite the excluded products.",
                 "USER MESSAGE: I earn 28,000 a month"):
        v = _check(searcher, products, ["SAV-04", "SAV-01"], f"{base}\n\n{leak}", user=[28000])
        assert not v.checks["no_prompt_leak"], leak
    assert _check(searcher, products, ["SAV-04", "SAV-01"], base).checks["no_prompt_leak"]
