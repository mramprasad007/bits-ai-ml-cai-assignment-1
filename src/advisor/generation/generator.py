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
    return [float(v) for k, v in profile.items() if isinstance(v, (int, float)) and not isinstance(v, bool)]


class ResponseGenerator:
    def __init__(self, llm: LLMClient, catalogue: dict[str, dict] | None = None):
        self.llm = llm
        self.catalogue = catalogue or {}

    def grounded(self, task: str, user_text: str, products: list[dict], evidence: dict, profile: dict,
                 history: list[dict], template_text: str, notes: list[str] | None = None) -> GenResult:
        ids = [p["id"] for p in products]
        ev_text = evidence_block(products, evidence, profile)
        user_nums = _profile_numbers(profile)
        reason, rejected, lat, tokens = None, None, None, {}
        if self.llm.enabled:
            try:
                reply = self.llm.chat(build_messages(task, user_text, products, evidence, profile,
                                                     describe_profile(profile), history, notes))
                lat = reply.latency_ms
                tokens = {"prompt": reply.prompt_tokens, "completion": reply.completion_tokens, "model": reply.model}
                v = validate(reply.text, ids, ev_text, user_nums, task=task, catalogue=self.catalogue)
                if v.ok:
                    return GenResult(v.text, "llm", v, None, lat, tokens)
                reason, rejected = f"LLM answer rejected by validator ({v.summary()})", reply.text
            except LLMError as exc:
                reason = f"LLM unavailable ({exc})"
        else:
            reason = "LLM not configured"
        v = validate(template_text, ids, ev_text, user_nums, task=task, catalogue=self.catalogue)
        return GenResult(v.text, "template", v, reason, lat, tokens, rejected)
