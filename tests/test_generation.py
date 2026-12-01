"""Owner: Nikitha Raj (2024ac05644) - prompts, output validation, LLM fallback."""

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
    return [products[i] for i in ids], searcher.product_evidence("fees", ids, sections=["fees"])


def test_validator_accepts_grounded_answer(searcher, products):
    prods, ev = _evidence(searcher, products, ["CC-03"])
    text = "The Meridian Voyager card [CC-03] has an annual fee of 2,999 rupees and a 2% forex markup."
    v = validate(text, ["CC-03"], evidence_block(prods, ev, {}))
    assert v.ok and v.checks["disclaimer"] is False and v.text.endswith(DISCLAIMER)   # repaired, not failed


def test_validator_rejects_hallucinated_product_and_number(searcher, products):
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
    v = validate("[FD-02] allows up to 1.5 lakh rupees, i.e. 150,000 rupees.", ["FD-02"],
                 "[FD-02] ... maximum of 1.5 lakh rupees ... Minimum deposit: 1,000 rupees")
    assert v.checks["numbers_grounded"]


def test_prompt_contains_rules_evidence_and_memory(searcher, products):
    prods, ev = _evidence(searcher, products, ["CC-03"])
    msgs = build_messages("detail", "fees?", prods, ev, {"monthly_income_inr": 80000}, "monthly income: 80,000 rupees", [])
    assert msgs[0]["role"] == "system" and "Use ONLY the facts" in msgs[0]["content"]
    assert "[CC-03]" in msgs[1]["content"] and "80,000" in msgs[1]["content"] and "§fees" in msgs[1]["content"]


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
