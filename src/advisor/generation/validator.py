"""Output validation (L2/L3): every assistant answer that carries product facts is checked before it is shown.

Checks
  1. citation_present   - at least one [PRODUCT-ID] when products were provided
  2. citation_valid     - every cited id is one of the products in the evidence (no hallucinated products)
  3. numbers_grounded   - every rate / amount / fee in the answer occurs in the evidence, key facts or the
                          user's own stated numbers (no invented figures)
  4. policy             - no approval guarantees or personalised investment advice
  5. names_in_evidence  - a catalogue product mentioned by NAME (even without an id) must be in the evidence
  6. consistent         - recommendations only: every evidence product already passed the user's filters, so any
                          sentence (or bullet under an "Excluded:" header) calling one of them excluded / not
                          eligible / not a fit is a contradiction
  7. comparisons_true   - "higher / lower annual fee, joining fee, interest rate, income requirement" claims about a
                          product are checked against the catalogue figures of the other products in the answer
  8. no_prompt_leak     - the answer must not echo prompt labels or instructions ("USER MESSAGE:", "SYSTEM NOTES",
                          "do not name or cite ...")
  9. disclaimer         - repaired (appended) if missing; never a failure on its own

If any of checks 1-8 fails, the generator discards the LLM answer and uses the deterministic template answer.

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


NEGATIVE_RE = re.compile(
    r"\b(?:excluded?|left out|not eligible|ineligible|not (?:suitable|a (?:good )?fit)|"
    r"(?:does|do|did)(?: not|n't) (?:fit|meet|qualify|suit|match)|fails? to (?:meet|qualify))\b",
    re.IGNORECASE,
)


BULLET_RE = re.compile(r"^(?:[-*\u2022]|\d+[.)])\s")
COMPARE_RE = re.compile(
    r"\b(higher|lower|more|less|cheaper|costlier|greater|smaller|larger)\s+(?:an?\s+)?"
    r"(annual fees?|joining fees?|fees?|interest(?: rates?)?|rates?|minimum (?:monthly )?income(?: requirement)?|income requirement)",
    re.IGNORECASE,
)
PROMPT_LEAK_RE = re.compile(
    r"REMEMBERED USER CRITERIA|RECENT CONVERSATION:|EVIDENCE:|SYSTEM NOTES|TASK:|USER MESSAGE:|Key facts:|"
    r"do not name or cite|you may say this|rules you must follow",
    re.IGNORECASE,
)
UP_WORDS = {"higher", "more", "costlier", "greater", "larger"}


def _attribute(phrase: str) -> str:
    phrase = phrase.lower()
    if "joining" in phrase:
        return "joining_fee_inr"
    if "fee" in phrase:
        return "annual_fee_inr"
    if "income" in phrase:
        return "min_monthly_income_inr"
    return "rate_pct"


def _units(text: str) -> list[tuple[str, bool]]:
    """Split into sentences, marking each as negative (excluded / not eligible ...). Bullets under a short negative
    header such as "Excluded:" inherit the header's meaning even if they don't repeat the word."""
    units: list[tuple[str, bool]] = []
    in_negative_list = False
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            in_negative_list = False
            continue
        if NEGATIVE_RE.search(line) and (line.endswith(":") or len(line.split()) <= 4):
            in_negative_list = True
            continue
        if in_negative_list and BULLET_RE.match(line):
            units.append((line, True))
            continue
        in_negative_list = False
        units += [(s, bool(NEGATIVE_RE.search(s))) for s in re.split(r"(?<=[.!?])\s+", line) if s]
    return units


def _position(sentence: str, pid: str, name: str) -> int:
    s = sentence.lower()
    hits = [i for i in (s.find(pid.lower()), s.find(name.lower()), s.find(_short_name(name))) if i >= 0]
    return min(hits) if hits else -1


def _short_name(name: str) -> str:
    """First three words ("Kestrel Flexi Sweep"): how a product is usually referred to in free text."""
    return " ".join(name.split()[:3]).lower()


def _mentions(sentence: str, pid: str, name: str) -> bool:
    s = sentence.lower()
    return pid.lower() in s or name.lower() in s or _short_name(name) in s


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
             require_citation: bool = True, task: str | None = None,
             catalogue_names: dict[str, str] | None = None,
             catalogue: dict[str, dict] | None = None) -> ValidationResult:
    checks: dict[str, bool] = {}
    issues: list[str] = []

    # 1-2. Citations: at least one, and none pointing outside the evidence.
    cited = CITE_RE.findall(text)
    checks["citation_present"] = bool(cited) or not require_citation or not evidence_ids
    if not checks["citation_present"]:
        issues.append("no [PRODUCT-ID] citation")

    unknown = sorted(set(cited) - set(evidence_ids))
    checks["citation_valid"] = not unknown
    if unknown:
        issues.append(f"cites products not in evidence: {unknown}")

    # 3. Numeric grounding: only figures with a money / % / lakh unit are checked, so ordinary numbers such as
    # "2 cards" or a tenure in years do not trigger false failures.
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

    # 4. Policy: no approval guarantees or investment advice.
    checks["policy"] = POLICY_RE.search(text) is None
    if not checks["policy"]:
        issues.append("policy violation (approval guarantee / investment advice)")

    # 5. Products named in free text without an [ID] must still be in the evidence.
    catalogue = catalogue or {}
    names = catalogue_names or {pid: prod["name"] for pid, prod in catalogue.items()}
    # remove evidence products' names first (longest first) so "Kestrel Home Loan Balance Transfer" in the evidence
    # does not look like a mention of "Kestrel Home Loan"
    scrubbed = text.lower()
    for pid in sorted((p for p in evidence_ids if p in names), key=lambda p: -len(names[p])):
        scrubbed = scrubbed.replace(names[pid].lower(), " ").replace(_short_name(names[pid]), " ")
    outside = sorted(pid for pid, name in names.items()
                     if pid not in evidence_ids and _short_name(name) in scrubbed)
    checks["names_in_evidence"] = not outside
    if outside:
        issues.append(f"mentions products not in evidence by name: {outside}")

    # 6. Consistency (recommendations only): a recommended product must not also be described as excluded.
    units = _units(text)
    contradictions = []
    if task == "recommend":
        for sentence, negative in units:
            if negative:
                contradictions += [p for p in evidence_ids if _mentions(sentence, p, names.get(p, p))]
    checks["consistent"] = not contradictions
    if contradictions:
        issues.append(f"calls recommended products excluded / ineligible: {sorted(set(contradictions))}")

    # 7. Comparisons: for each "higher / lower <attribute>" phrase, the subject is the nearest product mentioned
    # before the phrase, and it is compared with the "than ..." product or, if none, the other products mentioned.
    false_comparisons = []
    if catalogue and len(evidence_ids) >= 2:
        for sentence, _ in units:
            for m in COMPARE_RE.finditer(sentence):
                attr = _attribute(m.group(2))
                pos = {p: _position(sentence, p, names.get(p, p)) for p in evidence_ids}
                mentioned = sorted((i, p) for p, i in pos.items() if i >= 0)
                if not mentioned:
                    continue
                before = [p for i, p in mentioned if i < m.start()]
                subject = before[-1] if before else mentioned[0][1]
                than = re.match(r"\s*than\s+([^.;:!?]*)", sentence[m.end():], re.IGNORECASE)
                if than:
                    # explicit comparison point: check it only if it is a product in this answer, otherwise the
                    # claim is about something else (e.g. catalogue text "than the regular savings account")
                    others = [p for p in evidence_ids if p != subject and _position(than.group(1), p, names.get(p, p)) >= 0]
                    if not others:
                        continue
                else:
                    others = [p for _, p in mentioned if p != subject] or [p for p in evidence_ids if p != subject]
                value = (catalogue.get(subject) or {}).get(attr)
                other_values = [(catalogue.get(o) or {}).get(attr) for o in others]
                other_values = [v for v in other_values if v is not None]
                if value is None or not other_values:
                    continue
                up = m.group(1).lower() in UP_WORDS
                if (up and not value > max(other_values)) or (not up and not value < min(other_values)):
                    false_comparisons.append(f"{subject}: '{m.group(0)}'")
    checks["comparisons_true"] = not false_comparisons
    if false_comparisons:
        issues.append(f"comparison contradicts catalogue figures: {false_comparisons[:3]}")

    # 8. Prompt leak: the answer must not echo the prompt's section labels or rules.
    leaks = sorted({m.group(0) for m in PROMPT_LEAK_RE.finditer(text)})
    checks["no_prompt_leak"] = not leaks
    if leaks:
        issues.append(f"echoes prompt text: {leaks[:3]}")

    # 9. Disclaimer: repaired rather than failed. Only the first 40 characters are compared so small wording
    # changes at the end of the LLM's line still count.
    repaired = text.rstrip()
    checks["disclaimer"] = DISCLAIMER.lower()[:40] in repaired.lower()
    if not checks["disclaimer"]:
        repaired = f"{repaired}\n\n{DISCLAIMER}"

    # The disclaimer is deliberately left out of `ok`: it has already been repaired above.
    ok = all(checks[k] for k in ("citation_present", "citation_valid", "numbers_grounded", "policy",
                                 "names_in_evidence", "consistent", "comparisons_true",
                                 "no_prompt_leak"))
    return ValidationResult(ok, checks, issues, repaired)
