"""Owner: Ram Prasad M (2025aa05720) - input preprocessing and validation."""

from advisor.preprocess import preprocess


def test_empty_and_symbol_only_input_is_rejected():
    assert preprocess("   ").empty
    assert preprocess("?!...").empty
    assert preprocess(None).empty


def test_whitespace_and_control_characters_are_normalised():
    p = preprocess("  credit\tcard \x07 with   lounge \n access ")
    assert p.text == "credit card with lounge access"


def test_long_input_is_truncated_on_a_word_boundary():
    p = preprocess("savings " * 200, max_chars=50)
    assert p.truncated and len(p.text) <= 50 and not p.text.endswith(" ")


def test_pii_is_redacted():
    p = preprocess("my card 4111 1111 1111 1111, PAN ABCDE1234F, call 9876543210 or a@b.com")
    assert {"card number", "PAN", "phone number", "e-mail address"} <= set(p.pii)
    for secret in ("4111", "ABCDE1234F", "9876543210", "a@b.com"):
        assert secret not in p.text


def test_amounts_are_not_mistaken_for_pii():
    for msg in ("I earn 35,000 a month", "loan of 1,50,000", "deposit 250000 for 12 months", "income 8 lpa"):
        assert preprocess(msg).pii == [], msg
