"""Owner: Lanjewar Ruchika Murlidhar (2025ab05091) - L5 memory: extraction, store, reference resolution."""

import pytest

from advisor.memory.extractor import describe_profile, extract
from advisor.memory.references import resolve
from advisor.memory.store import MemoryStore


# ---------------------------------------------------------------- extractor
@pytest.mark.parametrize("text,expected", [
    ("My salary is 35,000 a month", 35000),
    ("I earn 60k per month", 60000),
    ("my income is 12 lakh per annum", 100000),
    ("I make 9 LPA", 75000),
    ("take home 1.2 lakh monthly", 120000),
])
def test_income_is_normalised_to_monthly_rupees(text, expected):
    assert extract(text).updates["monthly_income_inr"] == expected


def test_age_is_not_read_as_tenure():
    ex = extract("I am 24 years old")
    assert ex.updates["age"] == 24 and ex.updates["senior_citizen"] is False
    assert "tenure_months" not in ex.updates


def test_senior_and_tenure_together():
    ex = extract("I am 62 and retired. Show me fixed deposits for 12 months")
    assert ex.updates["category"] == "fixed_deposit"
    assert ex.updates["age"] == 62 and ex.updates["senior_citizen"] is True
    assert ex.updates["tenure_months"] == 12


@pytest.mark.parametrize("text,key,value", [
    ("I don't want to maintain a minimum balance", "max_min_balance_inr", 0),
    ("zero balance account please", "max_min_balance_inr", 0),
    ("a lifetime free card", "max_annual_fee_inr", 0),
    ("annual fee under 1,000", "max_annual_fee_inr", 1000),
    ("deposits paying at least 7%", "min_rate_pct", 7.0),
    ("home loan below 8.5%", "max_rate_pct", 8.5),
])
def test_limits(text, key, value):
    assert extract(text).updates[key] == value


@pytest.mark.parametrize("text,cat", [
    ("credit card with lounge access", "credit_card"),
    ("savings account with a good debit card", "savings_account"),
    ("any FD for 2 years?", "fixed_deposit"),
    ("I want to buy a used car", "car_loan"),
    ("loan for my masters abroad", "education_loan"),
    ("recurring deposit", "recurring_deposit"),
])
def test_category_detection(text, cat):
    assert extract(text).updates["category"] == cat


def test_forget_and_reset_commands():
    assert extract("forget my income").forget == ["monthly_income_inr"]
    assert extract("please start over").forget_all
    assert extract("forget everything").forget_all


def test_sort_request_is_per_turn_not_a_slot():
    ex = extract("which one pays the highest interest?")
    assert ex.sort_by == "rate_desc" and "sort_by" not in ex.updates


def test_describe_profile():
    assert "monthly income: 35,000 rupees" in describe_profile({"monthly_income_inr": 35000})
    assert describe_profile({}) == "nothing yet"


# ---------------------------------------------------------------- store
def test_profile_upsert_union_and_audit(tmp_path):
    m = MemoryStore(tmp_path / "m.sqlite3")
    m.ensure_session("s")
    c1 = m.update_profile("s", {"category": "credit_card", "preferences": ["travel"]}, 1)
    c2 = m.update_profile("s", {"preferences": ["lounge"], "category": "credit_card"}, 2)
    assert m.get_profile("s")["preferences"] == ["lounge", "travel"]          # set union
    assert [c["key"] for c in c1] == ["category", "preferences"]
    assert [c["key"] for c in c2] == ["preferences"]                           # unchanged category not logged
    assert [e["action"] for e in m.events("s")] == ["set", "set", "update"]


def test_forget_reset_and_persistence_across_instances(tmp_path):
    db = tmp_path / "m.sqlite3"
    m = MemoryStore(db)
    m.ensure_session("s")
    m.update_profile("s", {"monthly_income_inr": 50000, "age": 30}, 1)
    m.set_state("s", "shortlist", ["CC-01", "CC-02"])
    m.close()
    m2 = MemoryStore(db)                                       # a new process opening the same file
    assert m2.ensure_session("s") is True
    assert m2.get_profile("s") == {"age": 30, "monthly_income_inr": 50000}
    assert m2.get_state("s", "shortlist") == ["CC-01", "CC-02"]
    m2.forget("s", ["monthly_income_inr"], 2)
    assert m2.get_profile("s") == {"age": 30}
    m2.reset("s", 3)
    assert m2.get_profile("s") == {} and m2.get_state("s", "shortlist") is None


def test_recent_turns_window_is_chronological(tmp_path):
    m = MemoryStore(tmp_path / "m.sqlite3")
    m.ensure_session("s")
    for i in range(1, 5):
        m.add_turn("s", i, "user", f"u{i}")
        m.add_turn("s", i, "assistant", f"a{i}")
    assert [t["text"] for t in m.recent_turns("s", 4)] == ["u3", "a3", "u4", "a4"]


# ---------------------------------------------------------------- references
CAT = {"CC-01": {"name": "Meridian Freedom Credit Card"}, "CC-03": {"name": "Meridian Voyager Travel Credit Card"},
       "CC-07": {"name": "Kestrel Everyday Rewards Credit Card"}}
SHORT = ["CC-03", "CC-07", "CC-01"]


@pytest.mark.parametrize("text,ids,method", [
    ("compare the first two", ["CC-03", "CC-07"], "ordinal"),
    ("fees of the second one?", ["CC-07"], "ordinal"),
    ("option 3 please", ["CC-01"], "ordinal"),
    ("compare 1 and 3", ["CC-03", "CC-01"], "ordinal"),
    ("compare them", SHORT, "all"),
    ("tell me about cc-03", ["CC-03"], "explicit_id"),
    ("what about the Voyager", ["CC-03"], "name"),
    ("is it lifetime free?", ["CC-07"], "focus"),
])
def test_reference_resolution(text, ids, method):
    r = resolve(text, SHORT, "CC-07", CAT)
    assert (r.product_ids, r.method, r.error) == (ids, method, None)


def test_out_of_range_and_missing_shortlist_are_errors():
    assert "only showed 3" in resolve("compare the fifth one", SHORT, None, CAT).error
    assert resolve("the second one", [], None, CAT).error
