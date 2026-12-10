"""Every way of saying the 10-minute window maps to the same feature; never to a plain event field."""
import pytest

from app.compiler import compile_rule_text

O = "(transfers, MFS cash-outs, card payments or bill payments)"
WINDOWS = [
    "in the 10 minutes before this one", "in the 10 minutes before this event",
    "during the 10 minutes before this payment", "in the 10 minutes leading up to this one",
    "in the last 10 minutes before this one", "in the previous 10 minutes",
    "over the 10 minutes before this one", "in the 10 minutes preceding this one", "in the 10 minutes before it",
    "from 10 minutes before this one up to this one", "whose time falls in the 10 minutes before this one",
    "in the 10-minute window before this one", "in the 10 minute period before this event",
]


@pytest.mark.parametrize("w", WINDOWS)
def test_window_wording(w):
    t = f"If the number of outgoing payments {O} from the same account {w} is 3 or more, hold it as mule activity and keep checking the rest."
    r = compile_rule_text(t)
    assert r["when"] == {"fact": "f.out_count_10m", "op": "gte", "value": 3}
    assert (r["then"]["decision"], r["then"]["reason"], r["stop"]) == ("HOLD", "MULE_ACTIVITY", False)
