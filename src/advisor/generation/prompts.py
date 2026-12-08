"""Prompt construction (L2 controlled output). The LLM only sees retrieved evidence, the remembered criteria and a
short window of recent turns, and is told to cite every product fact with its [PRODUCT-ID].

Owner: Nikitha Raj (2024ac05644)
"""

from __future__ import annotations

import re

from advisor.generation.facts import headline, key_facts
from advisor.retrieval.ingest import Chunk

# Matches a citation such as " [CC-03]" (with its leading space) so it can be stripped from earlier turns.
CITATION_RE = re.compile(r"\s*\[[A-Z]{2,3}-\d{2}\]")
# Every product answer must end with this line. The validator appends it if the LLM leaves it out.
DISCLAIMER ="Information only, from a synthetic product catalogue; this is not financial advice."

# Each numbered rule has a matching validator check, so a rule the model ignores is caught after generation:
#   1, 3 -> numbers_grounded / names_in_evidence    2 -> citation_present / citation_valid
#   5    -> policy                                  7 -> disclaimer (repaired)
# The block labels used in the user message (EVIDENCE, RECENT CONVERSATION, SYSTEM NOTES ...) are also listed in
# the validator's PROMPT_LEAK_RE, so an answer that echoes them is rejected.
SYSTEM_PROMPT = f"""You are the Banking Product Information Advisor, a conversational assistant that explains retail
banking products (savings accounts, fixed and recurring deposits, credit cards, personal/home/car/education loans)
from a fixed product catalogue.

Rules you must follow:
1. Use ONLY the facts in the EVIDENCE block. Never use outside knowledge about real banks, rates or fees.
2. Cite every product you mention with its id in square brackets, e.g. [CC-03]. Mention and cite ONLY the products
   listed in EVIDENCE - never products from RECENT CONVERSATION or SYSTEM NOTES.
3. Copy numbers (rates, fees, incomes, tenures) exactly as written in EVIDENCE. Do not compute EMIs, totals or
   returns, and do not round.
4. If the evidence does not answer the question, say so plainly and suggest what the user could ask instead.
5. Do not give personalised investment, tax or legal advice, do not promise loan or card approval, and do not ask
   for account numbers, card numbers, passwords, PAN or Aadhaar.
6. Use the user's remembered criteria to explain why a product fits or does not fit. Be concise: at most about
   150 words, plain text, short bullet points allowed. No markdown tables or headings.
7. End with exactly this line: "{DISCLAIMER}"
"""

# One instruction per grounded action in the orchestrator; the task name is also passed to the validator, which
# runs the "consistent" check only for "recommend".
TASK_INSTRUCTIONS = {
    "recommend": "Present the matching products in the order given, one bullet each, with the key reason each "
                 "fits the user's criteria. If some products were excluded by the user's criteria, mention that briefly.",
    "detail": "Answer the user's question about the referenced product(s) using the evidence sections.",
    "compare": "A comparison table has already been shown to the user. Write a short summary (2-4 bullets) of the "
               "most important differences between the products and which criteria each one suits. Do not repeat "
               "the whole table.",
}


def evidence_block(products: list[dict], evidence: dict[str, list[tuple[Chunk, float]]], profile: dict) -> str:
    """Render the EVIDENCE block, one paragraph per product:

        [CC-03] <name> (<bank>, <category>)
          Key facts: Annual fee: 2,999 rupees; Joining fee: ...; ...
          §fees: <section text>

    The same string is given to the validator, so "grounded" means "present in what the model was shown".
    Key facts come from facts.key_facts, the formatter the templates use too, so figures are written the same way.
    """
    parts = []
    for p in products:
        facts = "; ".join(f"{k}: {v}" for k, v in key_facts(p, profile).items())
        lines = [f"[{p['id']}] {headline(p)}", f"  Key facts: {facts}"]
        for chunk, _ in evidence.get(p["id"], []):
            # drop the "<name> (<bank>, <category>) - <section>:" header; the headline line above already says it
            body = chunk.text.split(": ", 1)[-1]
            lines.append(f"  §{chunk.section}: {body}")
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def build_messages(task: str, user_text: str, products: list[dict], evidence: dict, profile: dict,
                   profile_summary: str, history: list[dict], notes: list[str] | None = None) -> list[dict]:
    """Build the chat messages: the fixed system prompt, then one user message made of labelled blocks.

    The blocks go from context to request (criteria, recent turns, evidence, notes, task, user message), so the
    user's actual question is the last thing the model reads. Each history turn is cut to 300 characters to keep
    the prompt short for a small local model.
    """
    # earlier answers are context only: their [ID] citations are removed so they are not re-cited by mistake
    hist = "\n".join(f"{h['role']}: {CITATION_RE.sub('', h['text'])[:300]}" for h in history) or "(no earlier turns)"
    note_txt = "\n".join(f"- {n}" for n in (notes or [])) or "- none"
    user_msg = (
        f"REMEMBERED USER CRITERIA: {profile_summary}\n\n"
        f"RECENT CONVERSATION:\n{hist}\n\n"
        f"EVIDENCE:\n{evidence_block(products, evidence, profile)}\n\n"
        f"SYSTEM NOTES:\n{note_txt}\n\n"
        f"TASK: {TASK_INSTRUCTIONS[task]}\n\n"
        f"USER MESSAGE: {user_text}"
    )
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user_msg}]
