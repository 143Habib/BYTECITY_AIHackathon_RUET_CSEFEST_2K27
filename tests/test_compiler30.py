"""Final-hour review: wordings where a condition was lost or read as the wrong field."""
import pytest

from app.compiler import compile_rule_text

L = lambda f, o, v: {"fact": f, "op": o, "value": v}  # noqa: E731
O = ", hold it as card testing and keep checking the rest."
CARD = L("event.type", "eq", "CARD_TXN")

CASES = [
    ('If it\'s a card payment at a merchant outside "BD"' + O,
     {"all": [CARD, L("event.merchant.country", "neq", "BD")]}),
    ('If it\'s a card payment at a merchant in "AE"' + O,
     {"all": [CARD, L("event.merchant.country", "eq", "AE")]}),
    ('If the merchant is outside "BD"' + O, L("event.merchant.country", "neq", "BD")),
    ('If it\'s a card payment made online at a merchant whose country is not "BD"' + O,
     {"all": [L("event.entry_mode", "eq", "ONLINE"), L("event.merchant.country", "neq", "BD")]}),
    ('If it\'s a card payment made online at a merchant outside "BD" and the amount is 5000 Taka or more' + O,
     {"all": [L("event.entry_mode", "eq", "ONLINE"), L("event.merchant.country", "neq", "BD"),
              L("event.amount", "gte", 5000)]}),
    ('If it\'s a bill payment for "GAMBLING"' + O,
     {"all": [L("event.type", "eq", "BILL_PAY"), L("event.biller_category", "eq", "GAMBLING")]}),
    ('If it\'s a bill payment for "GAMBLING" or "BETTING"' + O,
     {"all": [L("event.type", "eq", "BILL_PAY"), L("event.biller_category", "in", ["GAMBLING", "BETTING"])]}),
    ("If the account had not been active for 180 days or more before tonight and the amount is 30000 Taka or more" + O,
     {"all": [L("event.customer.last_active_days", "gte", 180), L("event.amount", "gte", 30000)]}),
    ("If the customer has not been active for 90 days or more" + O, L("event.customer.last_active_days", "gte", 90)),
]


@pytest.mark.parametrize("text,when", CASES)
def test_final_hour_wordings(text, when):
    assert compile_rule_text(text)["when"] == when
