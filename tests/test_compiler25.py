"""Clause joiners other than 'and'/'or' never let a second condition fall off the end of a comparison."""
import pytest

from app.compiler import compile_rule_text

E = ", hold it as mule activity and keep checking the rest."
A = "the amount is at least 5000 Taka"
B = "the customer is a student"
BOTH = {"all": [{"fact": "event.amount", "op": "gte", "value": 5000},
                {"fact": "event.customer.segment", "op": "eq", "value": "STUDENT"}]}
ANY = {"any": BOTH["all"]}


@pytest.mark.parametrize("joiner", [" & ", " + ", " -- ", " plus ", " while ", " as well as ", " along with "])
def test_joiners_mean_and(joiner):
    assert compile_rule_text("If " + A + joiner + B + E)["when"] == BOTH


def test_and_or_means_or():
    assert compile_rule_text("If " + A + " and/or " + B + E)["when"] == ANY


def test_one_or_more_of_these():
    assert compile_rule_text("If one or more of these holds: " + A + "; " + B + E)["when"] == ANY


@pytest.mark.parametrize("text", ["If " + A + " / " + B + E, "If " + A + " " + B + E])
def test_unjoined_second_clause_fails(text):
    with pytest.raises(Exception):
        compile_rule_text(text)


def test_yes_no_fact_with_stray_word_fails():
    with pytest.raises(Exception):
        compile_rule_text("If the payee is new the customer is a student" + E)


def test_yes_no_fact_typed_values_kept():
    assert compile_rule_text('If whether the payee is new is the string "yes"' + E)["when"]["value"] == "yes"
    assert compile_rule_text("If whether the payee is new is the number 1" + E)["when"]["value"] == 1
