"""Owner: Ram Prasad M (2025aa05720) - end-to-end conversation workflow (intent -> action -> memory -> answer)."""

import sqlite3

from advisor.orchestrator import Advisor


def test_multi_turn_context_filters_and_reference(advisor):
    s = "t-multi"
    r1 = advisor.chat(s, "I want a credit card with airport lounge access for travel")
    assert r1.intent == "search" and "CC-05" in r1.products
    r2 = advisor.chat(s, "My income is 80,000 a month")
    assert "CC-05" not in r2.products and r2.memory_changes[0]["key"] == "monthly_income_inr"
    r3 = advisor.chat(s, "Compare the first two")
    assert r3.intent == "compare" and r3.products == r2.products[:2] and "| Annual fee |" in r3.text
    r4 = advisor.chat(s, "What are the fees and eligibility for the second one?")
    assert r4.intent == "detail" and r4.products == [r2.products[1]] and "Your eligibility" in r4.text


def test_criteria_update_reranks_with_carried_over_topic(advisor):
    s = "t-sav"
    advisor.chat(s, "I'm looking for a savings account")
    r = advisor.chat(s, "My salary is 35,000 a month and I don't want to maintain a minimum balance")
    assert r.intent == "search" and r.extra["topic_carried_over"]
    assert all(advisor.products[p]["min_balance_inr"] == 0 for p in r.products)
    r = advisor.chat(s, "Which of these pays the highest interest?")
    assert r.products[0] == "SAV-04"


def test_cross_session_memory(settings):
    a1 = Advisor(settings)
    a1.chat("t-cross", "I am 62 years old. Show me fixed deposits for 12 months")
    a2 = Advisor(settings)                                   # simulates restarting the application
    hello = a2.chat("t-cross", "hi")
    assert "Welcome back" in hello.text and "age: 62" in hello.text
    r = a2.chat("t-cross", "Which one pays the highest interest?")
    assert r.products[0] == "FD-04" and "senior citizen" in r.text


def test_category_change_clears_topic_preferences_but_keeps_user_facts(advisor):
    s = "t-switch"
    advisor.chat(s, "credit card with lounge access, I earn 50k a month")
    advisor.chat(s, "now show me car loans for a used car")
    prof = advisor.memory.get_profile(s)
    assert prof["category"] == "car_loan" and prof["monthly_income_inr"] == 50000
    assert "lounge" not in prof["preferences"] and "used_car" in prof["preferences"]


def test_guardrails(advisor):
    s = "t-guard"
    assert advisor.chat(s, "Suggest something good for me").action == "clarify_category"
    assert advisor.chat(s, "Should I invest my savings in crypto?").action == "refuse (investment_advice)"
    assert advisor.chat(s, "Will I definitely get approved?").action == "refuse (approval)"
    assert advisor.chat(s, "check my account balance").action == "refuse (account_action)"
    assert advisor.chat(s, "Do you offer loans against gold jewellery?").action == "insufficient_evidence"
    assert advisor.chat(s, "   ").action == "reject_input"


def test_pii_is_never_persisted(advisor, settings):
    r = advisor.chat("t-pii", "My card number is 4111 1111 1111 1111, which card suits me?")
    assert "card number" in r.text and r.intent == "search"
    rows = sqlite3.connect(settings.memory_db).execute("SELECT text FROM turns WHERE session_id='t-pii'").fetchall()
    assert rows and all("4111" not in t for (t,) in rows)


def test_forget_and_reset(advisor):
    s = "t-forget"
    advisor.chat(s, "savings account, my salary is 40,000 a month")
    r = advisor.chat(s, "forget my income")
    assert r.intent == "forget" and "monthly_income_inr" not in advisor.memory.get_profile(s)
    assert advisor.chat(s, "start over").intent == "reset" and advisor.memory.get_profile(s) == {}


def test_every_grounded_answer_passes_validation(advisor, settings):
    import json
    rows = [json.loads(line) for line in open(settings.trace_path)]
    graded = [r for r in rows if r["validation"]]
    assert graded and all(r["validation"]["ok"] for r in graded)
