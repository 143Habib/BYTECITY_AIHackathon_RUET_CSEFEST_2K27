"""Durations: 'the last hour', '60 mins', '1 hour ago', 'half an hour', 'within N minutes before' are minutes;
the clock hour (txn.hour) is only the time of day, never a duration."""
import pytest

from app.compiler import compile_rule_text

E = ", hold it as mule activity and keep checking the rest."
F = "the customer has failed to log in 3 or more times "


@pytest.mark.parametrize("window,fact", [
    ("in the last hour", "f.failed_logins_60m"), ("in the 60 mins before this one", "f.failed_logins_60m"),
    ("in the 60min before this one", "f.failed_logins_60m"), ("within 60 minutes before this one", "f.failed_logins_60m"),
    ("in the hour before this one", "f.failed_logins_60m"), ("in the half hour before this one", "f.failed_logins_30m"),
    ("in an hour before this one", "f.failed_logins_60m"),
])
def test_duration_windows(window, fact):
    assert compile_rule_text("If " + F + window + E)["when"] == {"fact": fact, "op": "gte", "value": 3}


@pytest.mark.parametrize("ago,value", [("1 hour", 60), ("2 hours", 120), ("an hour", 60)])
def test_hours_ago_are_minutes(ago, value):
    assert compile_rule_text("If the customer's SIM was swapped " + ago + " ago or less" + E)["when"] == \
        {"fact": "f.mins_since_sim_swap", "op": "lte", "value": value}


@pytest.mark.parametrize("cond,when", [
    ("the hour of the transaction is 23 or later", {"fact": "txn.hour", "op": "gte", "value": 23}),
    ("the transaction happens at 2 o'clock or later", {"fact": "txn.hour", "op": "gte", "value": 2}),
    ("the hour is one of 0, 1, 2", {"fact": "txn.hour", "op": "in", "value": [0, 1, 2]}),
])
def test_clock_hour_still_read(cond, when):
    assert compile_rule_text("If " + cond + E)["when"] == when
