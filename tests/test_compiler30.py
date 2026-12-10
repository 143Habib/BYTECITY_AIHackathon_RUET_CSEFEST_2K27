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


T = L("event.type", "eq", "TRANSFER")
MORE = [
    ('If it\'s a transfer to the account "X-77"' + O, {"all": [T, L("event.counterparty.account_id", "eq", "X-77")]}),
    ('If it\'s a transfer to a payee at "Byte City Bank"' + O, {"all": [T, L("event.counterparty.bank", "eq", "Byte City Bank")]}),
    ('If it\'s a card payment at the merchant "M-55"' + O, {"all": [CARD, L("event.merchant.id", "eq", "M-55")]}),
    ('If it\'s a card payment with the card "K-1"' + O, {"all": [CARD, L("event.card_id", "eq", "K-1")]}),
    ('If it\'s an MFS cash-out through the agent "AG-9"' + O,
     {"all": [L("event.type", "eq", "MFS_CASHOUT"), L("event.agent_id", "eq", "AG-9")]}),
    ("If it's a transfer" + O, T),
    ("If it's a bill payment" + O, L("event.type", "eq", "BILL_PAY")),
]


@pytest.mark.parametrize("text,when", MORE)
def test_kind_with_named_field(text, when):
    assert compile_rule_text(text)["when"] == when


@pytest.mark.parametrize("text", ["If it's a transfer from a student" + O,
                                  'If it\'s a transfer to someone called "Rakib"' + O])
def test_kind_with_unread_rest_fails_instead_of_matching_every_event(text):
    with pytest.raises(Exception):
        compile_rule_text(text)
