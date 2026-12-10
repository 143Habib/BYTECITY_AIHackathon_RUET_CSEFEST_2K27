"""Fuzz with every single-condition phrasing the other compiler tests prove (163 leaves, including the
keyword-table Meaning wording), combined with groupings and six outcome placements."""
import importlib
import json
import random
import re

import pytest

from app.compiler import compile_rule_text
from tests import test_compiler_fuzz as fz

MODULES = ["tests.test_compiler4", "tests.test_compiler5", "tests.test_compiler6", "tests.test_compiler7",
           "tests.test_compiler12", "tests.test_compiler13", "tests.test_compiler14", "tests.test_compiler15", "tests.test_compiler16",
           "tests.test_compiler8", "tests.test_compiler18"]


def harvest():
    leaves = {}
    for mod in MODULES:
        for text, when, then, stop in importlib.import_module(mod).CASES:
            m = re.match(r"^If (.+?), (hold|decline|approve) it", text)
            if "fact" in when and m:
                leaves[m.group(1)] = when
    mm = importlib.import_module("tests.test_compiler_meanings")
    for k, v in mm.MEANINGS.items():
        leaves[v + " is 3 or more"] = {"fact": k, "op": "gte", "value": 3}
    for k, v in mm.STRING_MEANINGS.items():
        leaves[v + ' is "abc"'] = {"fact": k, "op": "eq", "value": "abc"}
    return list(leaves.items())


def placed(rng, base):
    text, cast, then, stop = base
    m = re.match(r"^If (.+), ((?:hold|decline|approve) it.+)\.$", text)
    if m:
        cond, out = m.group(1), m.group(2)
    else:
        m2 = re.match(r"^((?:Hold|Decline|Approve) it.+), when (.+)\.$", text)
        cond, out = m2.group(2), m2.group(1)
        out = out[0].lower() + out[1:]
    O = out[0].upper() + out[1:]
    f = rng.randrange(6)
    if f == 0:
        text = f"If {cond}, {out}."
    elif f == 1:
        text = f"{O}, when {cond}."
    elif f == 2:
        text = f"{cond[0].upper() + cond[1:]}. In that case, {out}."
    elif f == 3:
        text = f"When {cond}: {out}."
    elif f == 4 and "all" in cast and all("fact" in c for c in cast["all"]) and len(cast["all"]) in (2, 3) \
            and cond.startswith("all of these are true: "):
        n = {2: "two", 3: "three"}[len(cast["all"])]
        items = cond[len("all of these are true: "):].split("; ")
        text = f"{O} when {n} things come together: " + ", ".join(items[:-1]) + ", and " + items[-1] + "."
    else:
        text = f"Whenever {cond}, {out}."
    return text, cast, then, stop


@pytest.mark.parametrize("seed", range(6))
def test_fuzz_all_leaves(seed, monkeypatch):
    monkeypatch.setattr(fz, "LEAVES", harvest())
    rng = random.Random(1000 + seed)
    bad = []
    for _ in range(150):
        text, cast, then, stop = placed(rng, fz.rule(rng))
        r = compile_rule_text(text)
        got = (fz.norm(r["when"]), (r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"]), r["stop"])
        if got != (fz.norm(cast), then, stop):
            bad.append((text, json.dumps(r["when"])))
    assert not bad, bad[:3]
