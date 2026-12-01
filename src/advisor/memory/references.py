"""L5 memory read path: resolve references such as "the second one", "compare them", "CC-03" or "the Voyager card"
against the shortlist kept in working memory.

Owner: Lanjewar Ruchika Murlidhar (2025ab05091)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

ORDINALS = {
    "first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3,
    "fourth": 4, "4th": 4, "fifth": 5, "5th": 5,
}
ID_RE = re.compile(r"\b([A-Za-z]{2,3})-?(\d{2})\b")
# Words that cannot identify a product by name: bank / category words, and descriptors that users say as
# *criteria* ("a travel card", "a salary account"). Only distinctive name words (Voyager, Freedom, Everyday ...)
# resolve a reference; otherwise "credit card for travel" would wrongly resolve to "Voyager Travel Credit Card".
STOP = {"meridian", "kestrel", "bank", "card", "credit", "account", "savings", "loan", "deposit", "fixed",
        "recurring", "home", "car", "personal", "education", "the", "plus", "new", "balance", "minimum",
        "travel", "cashback", "rewards", "fuel", "digital", "premium", "senior", "citizen", "saver", "short",
        "term", "used", "instant", "regular", "basic", "smart", "salary", "tax", "transfer", "secured", "prime",
        "development", "loans", "cards", "accounts", "deposits"}


@dataclass
class Resolution:
    product_ids: list[str] = field(default_factory=list)
    method: str = "none"          # explicit_id | ordinal | all | name | focus | none
    error: str | None = None


def resolve(text: str, shortlist: list[str], focus: str | None, catalogue: dict[str, dict]) -> Resolution:
    t = text.lower()

    # 1. explicit product ids ("CC-03", "cc03")
    ids = []
    for a, b in ID_RE.findall(text):
        pid = f"{a.upper()}-{b}"
        if pid in catalogue and pid not in ids:
            ids.append(pid)
    if ids:
        return Resolution(ids, "explicit_id")

    # 2. ordinals / positions ("the second one", "option 2", "first two", "1 and 3", "last one")
    positions: list[int] = []
    m = re.search(r"\b(?:first|top)\s+(two|three|2|3)\b", t)
    if m:
        positions = list(range(1, {"two": 2, "three": 3}.get(m.group(1), int(m.group(1)) if m.group(1).isdigit() else 2) + 1))
    else:
        for word, pos in ORDINALS.items():
            if re.search(rf"\b{word}\b", t):
                positions.append(pos)
        for num in re.findall(r"(?:option|number|no\.?|#)\s*(\d)\b", t):
            positions.append(int(num))
        m = re.search(r"\b(\d)\s*(?:and|&|vs\.?|versus|,)\s*(\d)\b", t)
        if m and not positions:
            positions = [int(m.group(1)), int(m.group(2))]
        if re.search(r"\blast (?:one|option)\b", t) and shortlist:
            positions.append(len(shortlist))
    if positions:
        positions = sorted(dict.fromkeys(positions))
        if not shortlist:
            return Resolution([], "ordinal", "I haven't shown you any products yet, so I can't tell which one you mean.")
        bad = [p for p in positions if p > len(shortlist) or p < 1]
        if bad:
            return Resolution([], "ordinal",
                              f"I only showed {len(shortlist)} option(s) last time, so there is no option {bad[0]}.")
        return Resolution([shortlist[p - 1] for p in positions], "ordinal")

    # 3. "both", "them", "these", "all of them"
    if re.search(r"\b(both|them|these|those|all of them|all three|each of them)\b", t):
        if not shortlist:
            return Resolution([], "all", "I haven't shown you any products yet. Tell me what you are looking for first.")
        return Resolution(list(shortlist), "all")

    # 4. product name keywords ("the Voyager card", "Freedom") - shortlist first, then the whole catalogue
    words = set(re.findall(r"[a-z]+", t)) - STOP
    if words:
        def match(pid: str) -> bool:
            name_words = set(re.findall(r"[a-z]+", catalogue[pid]["name"].lower())) - STOP
            return bool(name_words & words) and any(len(w) > 3 for w in name_words & words)
        named = [pid for pid in shortlist if match(pid)]
        if not named:
            named = [pid for pid in catalogue if match(pid)]
        if 0 < len(named) <= 3:
            return Resolution(named, "name")

    # 5. pronouns referring to the product in focus ("it", "this one", "that card")
    if focus and re.search(r"\b(it|its|this one|that one|this card|that card|this account|that account|this loan|that loan|this|that)\b", t):
        return Resolution([focus], "focus")

    return Resolution([], "none")
