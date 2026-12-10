"""Amounts as people write them: thousands commas, Indian grouping, Tk/BDT/৳, k/lakh/crore, .00; quoted text is
kept exactly."""
import pytest

from app.compiler import compile_rule_text

E = ", hold it as mule activity and keep checking the rest."


@pytest.mark.parametrize("amount,value", [
    ("50,000 Taka", 50000), ("Tk 50000", 50000), ("BDT 50,000", 50000), ("50k Taka", 50000), ("৳50000", 50000),
    ("1,00,000 Taka", 100000), ("1.5 lakh Taka", 150000), ("50000.00 Taka", 50000), ("2.5k Taka", 2500),
    ("50,000", 50000),
])
def test_amount_spellings(amount, value):
    assert compile_rule_text("If the amount is at least " + amount + E)["when"] == \
        {"fact": "event.amount", "op": "gte", "value": value}


def test_grouped_amount_list():
    assert compile_rule_text("If the amount is one of 1,000 Taka, 2,000 Taka" + E)["when"]["value"] == [1000, 2000]


def test_small_number_list_is_not_merged():
    assert compile_rule_text("If the hour is one of 1, 2, 3" + E)["when"]["value"] == [1, 2, 3]


def test_quoted_number_kept_exactly():
    assert compile_rule_text('If the memo is "1,000"' + E)["when"]["value"] == "1,000"
