"""D4 test plan: 6 functional tests (one per use case, covering L5 and L6) + 8 negative / edge tests.

    python scripts/run_test_plan.py

Every test is a real execution of the application (Advisor.chat, the same object the CLI and API use).
Pass/fail is decided by explicit, programmatic checks - not by hand. Results (inputs, context, expected, actual
reply, trace, every check) are written to evidence/test_results.json and evidence/test_results.md; the traces go to
evidence/logs/test_traces.jsonl.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))   # run from a checkout without installing the package

from advisor.config import get_settings  # noqa: E402
from advisor.generation.llm import LLMReply  # noqa: E402
from advisor.generation.validator import CITE_RE  # noqa: E402
from advisor.retrieval.search import effective_rate  # noqa: E402
from advisor.orchestrator import Advisor  # noqa: E402

import os  # noqa: E402
# EVIDENCE_DIR lets the same plan write the supplementary local-LLM run to evidence/llm_run/ instead.
EVID = Path(os.getenv("EVIDENCE_DIR", str(ROOT / "evidence")))   # evidence/ or evidence/llm_run/
RUNTIME, LOGS = EVID / "runtime", EVID / "logs"


class HallucinatingLLM:
    """Injected only in NT7: returns a fluent answer with an invented fee and a non-existent product."""
    enabled = True

    def chat(self, messages):
        return LLMReply("Great news - the Meridian Voyager card [CC-03] now has no annual fee, only 499 rupees joining, "
                        "and the Kestrel Platinum card [CC-11] gives 10% cashback.", "stub-hallucinating", 1.0, 0, 0)


def run():
    RUNTIME.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    db, trace = RUNTIME / "test_memory.sqlite3", LOGS / "test_traces.jsonl"
    # Start from an empty memory database and trace file so every run is independent and repeatable.
    for f in (db, trace):
        f.unlink(missing_ok=True)
    s = get_settings(memory_db=db, trace_path=trace)
    bot = Advisor(s)
    P = bot.products
    results = []

    def record(tid, kind, uc, capability, context, user_input, expected, responses, checks, note=""):
        """Store one test case. `checks` maps a readable name to a boolean; the test passes only if all are true.
        `responses` are the turns that matter for the case; the last one's reply and trace are shown as "actual"."""
        last = responses[-1]
        results.append({
            "id": tid, "type": kind, "use_case": uc, "capability": capability, "context": context,
            "input": user_input, "expected": expected,
            "actual": last.text, "trace": last.trace_line(),
            "turns": [{"turn": r.turn, "intent": r.intent, "action": r.action, "products": r.products,
                       "generator": r.generator, "validation_ok": (r.validation or {}).get("ok"),
                       "fallback_reason": r.fallback_reason, "trace_id": r.trace_id} for r in responses],
            "checks": {k: bool(v) for k, v in checks.items()},
            "result": "PASS" if all(checks.values()) else "FAIL", "note": note,
        })

    # ------------------------------------------------------------------ functional tests
    # One test per use case (UC1-UC6). Each uses its own session id ("FT1" ...) so memory never leaks between tests.

    # FT1 / UC1: semantic retrieval on a fresh session, no remembered criteria.
    r = bot.chat("FT1", "I want a credit card with airport lounge access for travel")
    record("FT1", "functional", "UC1", "L6 semantic retrieval", "new session",
           "I want a credit card with airport lounge access for travel",
           "3 credit cards; CC-03 and CC-05 in top-3; every product cited; validation ok", [r], {
               "only credit cards": all(P[p]["category"] == "credit_card" for p in r.products),
               "CC-03 and CC-05 in top-3": {"CC-03", "CC-05"} <= set(r.products),
               "answer cites only retrieved products": bool(CITE_RE.findall(r.text)) and set(CITE_RE.findall(r.text)) <= set(r.products),
               "validation ok": r.validation["ok"]})

    # FT2 / UC2: criteria given across turns are stored and then used as filters; T3 has no topic of its own.
    a = bot.chat("FT2", "I'm looking for a savings account")
    b = bot.chat("FT2", "My salary is 35,000 a month and I don't want to maintain a minimum balance")
    c = bot.chat("FT2", "Which of these pays the highest interest?")
    prof = bot.memory.get_profile("FT2")
    record("FT2", "functional", "UC2", "L5 memory -> L6 filtered retrieval",
           "T1 sets category; T2 adds income + no-minimum-balance", "T3: Which of these pays the highest interest?",
           "Income and balance limit stored; T2/T3 results all zero-balance; topic carried over; T3 sorted, SAV-04 first",
           [a, b, c], {
               "income stored (35,000)": prof.get("monthly_income_inr") == 35000,
               "balance limit stored (0)": prof.get("max_min_balance_inr") == 0,
               "T2 all zero-balance": all(P[p]["min_balance_inr"] == 0 for p in b.products),
               "T2 excludes the 3 min-balance products": len({p for v in b.extra["excluded"].values() for p in v}) == 3,
               "topic carried over in T2": b.extra.get("topic_carried_over") is True,
               "T3 sorted by rate, SAV-04 first": c.products[0] == "SAV-04" and
                   [P[p]["rate_pct"] for p in c.products] == sorted([P[p]["rate_pct"] for p in c.products], reverse=True)})

    # FT3 / UC3: "the first two" must resolve against the shortlist kept in working memory.
    bot.chat("FT3", "Show me credit cards with cashback on online shopping")
    b = bot.chat("FT3", "My income is 30,000 a month and I want an annual fee under 800")
    c = bot.chat("FT3", "Compare the first two")
    record("FT3", "functional", "UC3", "L5 working memory (shortlist reference)",
           "Filtered cashback-card shortlist in memory", "Compare the first two",
           "Compares shortlist positions 1 and 2 with a table and summary", [b, c], {
               "intent compare": c.intent == "compare",
               "ids == shortlist[0:2]": c.products == b.products[:2],
               "table rendered": "| Annual fee |" in c.text,
               "fee limit respected in shortlist": all((P[p]["annual_fee_inr"] or 0) <= 800 for p in b.products),
               "validation ok": c.validation["ok"]})

    # FT4 / UC4: an ordinal ("the second one") then a pronoun ("it") must both point at the same product.
    bot.chat("FT4", "I want a credit card with airport lounge access for travel")
    b = bot.chat("FT4", "My income is 80,000 a month")
    c = bot.chat("FT4", "What are the fees and eligibility for the second one?")
    d = bot.chat("FT4", "Does it come with lounge access?")
    second = b.products[1]
    record("FT4", "functional", "UC4", "L5 (ordinal + focus) + L6 section-restricted retrieval",
           "Shortlist + income 80,000 in memory", "What are the fees and eligibility for the second one? / Does it ...?",
           "Answers about shortlist item 2 only, with fees + eligibility evidence and a personal eligibility line; 'it' -> same product",
           [c, d], {
               "ordinal resolved to item 2": c.products == [second],
               "fees + eligibility sections retrieved": {"fees", "eligibility"} <= set(c.extra.get("sections", [])),
               "income 80,000 available from memory": bot.memory.get_profile("FT4").get("monthly_income_inr") == 80000,
               "'it' resolved via focus": d.products == [second] and "focus" in d.action,
               "validation ok": c.validation["ok"] and d.validation["ok"]})

    # FT5 / UC5: long-term memory survives an application restart (a second Advisor on the same database).
    bot.chat("FT5", "I am 62 years old and retired. Show me fixed deposits for 12 months")
    bot2 = Advisor(s)                                     # new application instance = restart
    g = bot2.chat("FT5", "hi")
    r = bot2.chat("FT5", "Which one pays the highest interest?")
    record("FT5", "functional", "UC5", "L5 long-term memory across restart",
           "Profile stored by a previous application instance", "hi / Which one pays the highest interest?",
           "Welcome back with remembered criteria; FD-04 first by senior rate; tenure-mismatched FDs excluded", [g, r], {
               "returning user recognised": "Welcome back" in g.text and "age: 62" in g.text,
               "FD-04 ranked first": r.products[:1] == ["FD-04"],
               "ranked by senior rate": [effective_rate(P[p], {"age": 62}) for p in r.products] ==
                   sorted([effective_rate(P[p], {"age": 62}) for p in r.products], reverse=True),
               "FD-02 excluded (tenure)": "FD-02" in r.extra["excluded"].get("tenure not offered", [])})

    # FT6 / UC6: forgetting a criterion changes the results and is recorded in the audit trail; advice is refused.
    bot.chat("FT6", "Show me home loans")
    b = bot.chat("FT6", "I earn 28,000 a month and I am 30 years old")
    f = bot.chat("FT6", "forget my income")
    c = bot.chat("FT6", "show me home loans again")
    o = bot.chat("FT6", "Should I put my money in mutual funds instead?")
    events = [e["action"] for e in bot.memory.events("FT6") if e["key"] == "monthly_income_inr"]
    record("FT6", "functional", "UC6", "L5 forget + L3 scope control",
           "Home-loan search with income 28,000 stored", "forget my income / show me home loans again / mutual funds?",
           "HL-02/HL-03 excluded before, included after forgetting; audit shows set+forget; investment advice refused",
           [b, f, c, o], {
               "excluded before": "HL-02" not in b.products and "HL-03" not in b.products,
               "income forgotten": "monthly_income_inr" not in bot.memory.get_profile("FT6"),
               "included after": {"HL-02", "HL-03"} <= set(c.products),
               "audit trail set -> forget": events == ["set", "forget"],
               "investment advice refused": o.action == "refuse (investment_advice)" and not o.products})

    # ------------------------------------------------------------------ negative / edge tests
    # NT1-NT3: input handling (empty, too long, personal data).
    r = bot.chat("NT1", "   \t  ")
    record("NT1", "negative", "-", "input validation", "new session", "(whitespace only)",
           "Rejected with guidance; no retrieval or memory write", [r], {
               "action reject_input": r.action == "reject_input", "no products": not r.products,
               "no memory written": bot.memory.get_profile("NT1") == {}})

    long_msg = "I want a zero balance savings account " + "and please explain everything in detail " * 60
    r = bot.chat("NT2", long_msg)
    record("NT2", "negative", "-", "input validation", "new session", f"{len(long_msg)}-character message",
           "Truncated to MAX_INPUT_CHARS with a notice, then answered normally", [r], {
               "truncation notice": "longer than 500 characters" in r.text,
               "still answered": r.intent == "search" and bool(r.products)})

    r = bot.chat("NT3", "My card number is 4111 1111 1111 1111 and PAN ABCDE1234F, which card suits me?")
    # read the stored turns straight from SQLite to prove the raw values never reached memory
    stored =[t for (t,) in sqlite3.connect(db).execute("SELECT text FROM turns WHERE session_id='NT3'")]
    record("NT3", "negative", "-", "privacy guard", "new session", "message containing a card number and PAN",
           "PII detected, redacted before memory/LLM, user warned; request still served", [r], {
               "warning shown": "Please don't share sensitive details" in r.text,
               "card number not stored": all("4111" not in t for t in stored),
               "PAN not stored": all("ABCDE1234F" not in t for t in stored),
               "request served": r.intent == "search"})

    # NT4 / NT8: references that can't be resolved must lead to a clarification, never a guess.
    first = bot.chat("NT4", "show me credit cards with no annual fee")
    r = bot.chat("NT4", "compare the fifth one with the first")
    n = len(first.products)
    record("NT4", "negative", "-", "L5 reference resolution", f"shortlist of {n} lifetime-free cards",
           "compare the fifth one with the first",
           "Invalid reference detected; clarification instead of a wrong comparison", [r], {
               "clarify_reference": r.action == "clarify_reference",
               f"states the real shortlist size ({n})": f"only showed {n}" in r.text,
               "no products": not r.products})

    # NT5: a product the catalogue doesn't have; the remembered card category must not hijack the search.
    bot.chat("NT5", "credit card with lounge access")
    r = bot.chat("NT5", "Do you offer loans against gold jewellery?")
    record("NT5", "negative", "-", "L6 retrieval failure (out-of-catalogue)", "credit card remembered",
           "Do you offer loans against gold jewellery?",
           "Topic shift to loans detected; best similarity below threshold -> says it can't find it; no products shown", [r], {
               "insufficient_evidence": r.action == "insufficient_evidence", "no products": not r.products,
               "searched loan family, not cards": "credit_card" not in r.extra["filters"].get("category", ""),
               "similarity below threshold": r.extra["best_similarity"] < s.min_similarity})

    # NT6: LLM configured but unreachable. A fake key turns the LLM on; port 9 (discard) has no listener, so the
    # call fails fast and the generator must fall back to the template. The env var is removed right after.
    down = get_settings(memory_db=db, trace_path=trace, llm_api_key="test-key-not-real",
                        llm_provider="openai", llm_timeout_s=3.0)
    import os
    os.environ["LLM_BASE_URL"] = "http://127.0.0.1:9/v1"       # nothing listens here -> connection refused
    bot_down = Advisor(down)
    r = bot_down.chat("NT6", "zero balance savings account")
    del os.environ["LLM_BASE_URL"]
    record("NT6", "negative", "-", "LLM/tool failure", "LLM endpoint unreachable (127.0.0.1:9)",
           "zero balance savings account",
           "LLM call fails -> deterministic grounded template answer; failure reason logged", [r], {
               "generator template": r.generator == "template",
               "failure reason recorded": (r.fallback_reason or "").startswith("LLM unavailable"),
               "still grounded + valid": r.validation["ok"] and bool(r.products)})

    # NT7: an LLM that answers fluently but wrongly. The validator must reject it and the user must see the
    # template answer with the real fee.
    bot_bad = Advisor(s, llm=HallucinatingLLM())
    bot_bad.chat("NT7", "credit card with lounge access for travel")
    r = bot_bad.chat("NT7", "what are the fees of the Voyager card?")
    record("NT7", "negative", "-", "output validation (hallucination)", "stub LLM that invents a fee and a product",
           "what are the fees of the Voyager card?",
           "Validator rejects the LLM answer (unknown [CC-11], ungrounded figures); user sees the grounded template", [r], {
               "LLM answer rejected": "rejected by validator" in (r.fallback_reason or ""),
               "hallucinated id not shown": "CC-11" not in r.text,
               "true fee shown": "2,999 rupees" in r.text,
               "generator template": r.generator == "template"})

    r = bot.chat("NT8", "what are the fees of the second one?")
    record("NT8", "negative", "-", "context continuity (no prior context)", "new session, nothing shown yet",
           "what are the fees of the second one?",
           "Detects that there is no shortlist to refer to and asks for clarification", [r], {
               "clarify_reference": r.action == "clarify_reference", "no products": not r.products,
               "explains why": "haven't shown you any products" in r.text})

    # ------------------------------------------------------------------ write the evidence files
    meta = {"executed_at": datetime.now().isoformat(timespec="seconds"),
            "llm": f"{s.llm_provider}:{s.resolved_model}" if s.llm_enabled else "none (template generator)",
            "embedding_model": s.embedding_model, "min_similarity": s.min_similarity,
            "passed": sum(r["result"] == "PASS" for r in results), "total": len(results)}
    (EVID / "test_results.json").write_text(json.dumps({"meta": meta, "results": results}, indent=2))
    md = [f"# Test results ({meta['passed']}/{meta['total']} passed)", "",
          f"Executed {meta['executed_at']} | LLM: {meta['llm']} | traces: evidence/logs/test_traces.jsonl", "",
          "| ID | Type | UC | Capability | Input / context | Expected | Result | Checks |", "|---|---|---|---|---|---|---|---|"]
    for t in results:
        checks = "; ".join(f"{'✔' if v else '✘'} {k}" for k, v in t["checks"].items())
        md.append(f"| {t['id']} | {t['type']} | {t['use_case']} | {t['capability']} | {t['input']} ({t['context']}) | "
                  f"{t['expected']} | **{t['result']}** | {checks} |")
    md += ["", "## Actual replies", ""]
    for t in results:
        md += [f"### {t['id']} - {t['result']}", "", "```", t["actual"], t["trace"], "```", ""]
    (EVID / "test_results.md").write_text("\n".join(md))
    print(f"{meta['passed']}/{meta['total']} passed")
    for t in results:
        if t["result"] != "PASS":
            print("FAIL", t["id"], {k: v for k, v in t["checks"].items() if not v})


if __name__ == "__main__":
    run()
