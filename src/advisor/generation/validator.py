"""Output validation (L2/L3): every assistant answer that carries product facts is checked before it is shown.

Checks
  1. citation_present   - at least one [PRODUCT-ID] when products were provided
  2. citation_valid     - every cited id is one of the products in the evidence (no hallucinated products)
  3. numbers_grounded   - every rate / amount / fee in the answer occurs in the evidence, key facts or the
                          user's own stated numbers (no invented figures)
  4. policy             - no approval guarantees or personalised investment advice
  5. disclaimer         - repaired (appended) if missing; never a failure on its own

If any of checks 1-4 fails, the orchestrator discards the LLM answer and uses the deterministic template answer.

Owner: Nikitha Raj (2024ac05644)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from advisor.generation.prompts import DISCLAIMER

CITE_RE = re.compile(r"\[([A-Z]{2,3}-\d{2})(?:\s*§\s*\w+)?\]")
# a number that carries money / percentage / lakh meaning
FIG_RE = re.compile(
    r"(?:(?:₹|rs\.?|inr)\s*(\d[\d,]*(?:\.\d+)?))"
    r"|(\d[\d,]*(?:\.\d+)?)\s*(?:%|percent|per ?cent)"
    r"|(\d[\d,]*(?:\.\d+)?)\s*(?:rupees|lakhs?|lacs?|crores?)",
    re.IGNORECASE,
)
POLICY_RE = re.compile(
    r"guarantee(?:d)? (?:approval|to be approved)|you will (?:definitely |surely )?(?:get|be) approved|"
    r"approval is (?:certain|guaranteed)|you should invest|best investment|risk[- ]free returns?|"
    r"i recommend (?:investing|buying shares|stocks)",
    re.IGNORECASE,
)


@dataclass
class ValidationResult:
    ok: bool
    checks: dict[str, bool] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)
    text: str = ""                      # repaired text (disclaimer appended if needed)

    def summary(self) -> str:
        return "ok" if self.ok else "failed: " + "; ".join(self.issues)


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def allowed_numbers(evidence_text: str, extra: list[float] | None = None) -> set[float]:
    nums: set[float] = set()
    for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", evidence_text):
        try:
            v = _num(m.group(0))
        except ValueError:
            continue
        nums.update({v, round(v, 2)})
        # allow the same amount written in lakh, e.g. "150,000" <-> "1.5 lakh"
        if v >= 100_000:
            nums.add(round(v / 100_000, 2))
        if v < 1_000:
            nums.add(v * 100_000)
    for v in extra or []:
        nums.update({float(v), round(float(v) / 100_000, 2)})
    return nums


def validate(text: str, evidence_ids: list[str], evidence_text: str, user_numbers: list[float] | None = None,
             require_citation: bool = True) -> ValidationResult:
    checks: dict[str, bool] = {}
    issues: list[str] = []

    cited = CITE_RE.findall(text)
    checks["citation_present"] = bool(cited) or not require_citation or not evidence_ids
    if not checks["citation_present"]:
        issues.append("no [PRODUCT-ID] citation")

    unknown = sorted(set(cited) - set(evidence_ids))
    checks["citation_valid"] = not unknown
    if unknown:
        issues.append(f"cites products not in evidence: {unknown}")

    allowed = allowed_numbers(evidence_text, user_numbers)
    ungrounded = []
    for m in FIG_RE.finditer(text):
        raw = next(g for g in m.groups() if g)
        try:
            v = _num(raw)
        except ValueError:
            continue
        if v not in allowed and round(v, 2) not in allowed:
            ungrounded.append(m.group(0).strip())
    checks["numbers_grounded"] = not ungrounded
    if ungrounded:
        issues.append(f"figures not found in evidence: {ungrounded[:5]}")

    checks["policy"] = POLICY_RE.search(text) is None
    if not checks["policy"]:
        issues.append("policy violation (approval guarantee / investment advice)")

    repaired = text.rstrip()
    checks["disclaimer"] = DISCLAIMER.lower()[:40] in repaired.lower()
    if not checks["disclaimer"]:
        repaired = f"{repaired}\n\n{DISCLAIMER}"

    ok = all(checks[k] for k in ("citation_present", "citation_valid", "numbers_grounded", "policy"))
    return ValidationResult(ok, checks, issues, repaired)
