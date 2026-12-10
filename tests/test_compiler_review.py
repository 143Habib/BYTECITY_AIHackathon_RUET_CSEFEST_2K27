"""Phrasings found in an independent review: merchant/bill wording, device changes,
sentence-initial event kinds and elliptical second bounds."""
import pytest

from app.compiler import compile_rule_text

L = lambda f, o, v: {"fact": f, "op": o, "value": v}  # noqa: E731
O = ", hold it as an account takeover and keep checking the rest."

CASES = [
    ('If the merchant sells "JEWELRY"' + O, L("event.merchant.category", "eq", "JEWELRY")),
    ('If the merchant is in a country other than "BD"' + O, L("event.merchant.country", "neq", "BD")),
    ('If the merchant is based in "AE"' + O, L("event.merchant.country", "eq", "AE")),
    ('If the bill is for "GAMBLING"' + O, L("event.biller_category", "eq", "GAMBLING")),
    ("If the customer's device was changed 30 minutes ago or less" + O,
     L("f.mins_since_device_change", "lte", 30)),
    ("If the device was changed 15 minutes ago or less" + O, L("f.mins_since_device_change", "lte", 15)),
    ("For MFS cash-outs, if the amount is at least 25000 Taka" + O,
     {"all": [L("event.type", "eq", "MFS_CASHOUT"), L("event.amount", "gte", 25000)]}),
    ("On transfers or MFS cash-outs, if the amount is 10000 Taka or more" + O,
     {"all": [L("event.type", "in", ["TRANSFER", "MFS_CASHOUT"]), L("event.amount", "gte", 10000)]}),
    ("Hold it as an account takeover and keep checking the rest. For bill payments, this applies when the amount is more than 9000 Taka.",
     {"all": [L("event.type", "eq", "BILL_PAY"), L("event.amount", "gt", 9000)]}),
    ('For card payments, when the merchant\'s country is none of these: "BD"' + O,
     L("event.merchant.country", "not_in", ["BD"])),
    ("If the hour in Dhaka is 1 or more and 5 or less" + O,
     {"all": [L("txn.hour", "gte", 1), L("txn.hour", "lte", 5)]}),
    ("If the hour is 22 or more or 3 or less" + O,
     {"any": [L("txn.hour", "gte", 22), L("txn.hour", "lte", 3)]}),
    ("If the amount is 50000 Taka or more and the customer is elderly" + O,
     {"all": [L("event.amount", "gte", 50000), L("event.customer.segment", "eq", "ELDERLY")]}),
]


@pytest.mark.parametrize("text,when", CASES)
def test_review_phrasings(text, when):
    r = compile_rule_text(text)
    assert r["when"] == when
    assert r["then"]["decision"] in ("HOLD",)
    assert r["stop"] is False
