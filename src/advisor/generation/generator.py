"""Grounded response generation: try the LLM, validate, otherwise fall back to the deterministic template.

Owner: Nikitha Raj (2024ac05644)
"""

from __future__ import annotations

from dataclasses import dataclass, field

from advisor.generation.llm import LLMClient, LLMError
from advisor.generation.prompts import build_messages, evidence_block
from advisor.generation.validator import ValidationResult, validate
from advisor.memory.extractor import describe_profile


@dataclass
class GenResult:
    text: str
    generator: str                         # llm | template
    validation: ValidationResult
    fallback_reason: str | None = None
    llm_latency_ms: float | None = None
    tokens: dict = field(default_factory=dict)
    rejected_llm_text: str | None = None   # kept in the trace when validation rejected the LLM answer


def _profile_numbers(profile: dict) -> list[float]:
    # Numbers the user stated themselves (income, age, fee limits ...) may be echoed back in an answer without
    # appearing in the evidence, so they are passed to the validator as extra allowed figures.
    # bool is excluded explicitly because it is a subclass of int in Python (senior_citizen=True is not "1").
    return [float(v) for k, v in profile.items() if isinstance(v, (int, float)) and not isinstance(v, bool)]


class ResponseGenerator:
    def __init__(self, llm: LLMClient, catalogue: dict[str, dict] | None = None):
        self.llm = llm
        self.catalogue = catalogue or {}

    def grounded(self, task: str, user_text: str, products: list[dict], evidence: dict, profile: dict,
                 history: list[dict], template_text: str, notes: list[str] | None = None) -> GenResult:
        """Return a validated answer: the LLM's wording when it passes every check, otherwise the template.

        The caller always builds `template_text` first, so there is a safe answer even when the LLM is
        missing, times out or produces something the validator rejects.
        """
        ids = [p["id"] for p in products]
        # The same evidence text the LLM sees is what the validator checks numbers against, so a figure
        # counts as "grounded" only if it was actually in front of the model.
        ev_text = evidence_block(products, evidence, profile)
        user_nums = _profile_numbers(profile)
        reason, rejected, lat, tokens = None, None, None, {}
        if self.llm.enabled:
            # Path 1: LLM wording, accepted only if validation passes.
            try:
                reply = self.llm.chat(build_messages(task, user_text, products, evidence, profile,
                                                     describe_profile(profile), history, notes))
                lat = reply.latency_ms
                tokens = {"prompt": reply.prompt_tokens, "completion": reply.completion_tokens, "model": reply.model}
                v = validate(reply.text, ids, ev_text, user_nums, task=task, catalogue=self.catalogue)
                if v.ok:
                    return GenResult(v.text, "llm", v, None, lat, tokens)
                # Keep the rejected text so the trace shows exactly what the validator caught.
                reason, rejected = f"LLM answer rejected by validator ({v.summary()})", reply.text
            except LLMError as exc:
                reason = f"LLM unavailable ({exc})"
        else:
            reason = "LLM not configured"
        # Path 2: deterministic template. It is validated too, mainly so the disclaimer is appended and the
        # check results are recorded in the trace for every turn.
        v = validate(template_text, ids, ev_text, user_nums, task=task, catalogue=self.catalogue)
        return GenResult(v.text, "template", v, reason, lat, tokens, rejected)
