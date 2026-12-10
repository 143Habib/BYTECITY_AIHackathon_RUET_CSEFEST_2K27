"""English rule text -> compiled rule (Rule Language §1.1-1.7).

Deterministic compiler. Pipeline for one rule text:
  1. normalise quotes/whitespace, pull out "quoted literals" (kept exactly),
  2. read the outcome (decision, reason, freeze, stop) from the fixed outcome words,
  3. cut out the condition span,
  4. protect multi-word phrases that contain and/or/commas (value lists, event-kind
     lists, "or less"/"or more", "is missing or null", parentheticals),
  5. recursive-descent parse of the grouping words (both/either/all of these/...),
  6. map every leaf phrase to a keyword of the table + operator + typed value.
An unrecognised leaf subject compiles to a fact that is not in the keyword table,
which always reads as missing (Rule Language §1.6 item 5).
"""
from __future__ import annotations

import asyncio
import re

from .features import SPECS

PH_OPEN, PH_CLOSE = "⟦", "⟧"   # ⟦ ⟧ placeholders
KW_OPEN, KW_CLOSE = "⟨", "⟩"   # ⟨ ⟩ keywords


class CompileError(Exception):
    pass


# ======================================================================= outcome

REASONS = [
    (r"no fraud reason|reason:?\s+none", "NONE"),
    (r"account[\s_-]+take[\s_-]?over", "ACCOUNT_TAKEOVER"),
    (r"mule[\s_-]+activity", "MULE_ACTIVITY"),
    (r"social[\s_-]+engineering[\s_-]+scam", "SOCIAL_ENGINEERING_SCAM"),
    (r"card[\s_-]+testing", "CARD_TESTING"),
    (r"dormant(?:[\s_-]+account)?[\s_-]+reactivation", "DORMANT_REACTIVATION"),
]
DECISION_RE = re.compile(
    r"\b(approve|approves|approved|approving|hold|holds|holding|held|decline|declines|declined|declining)\b")
STOP_TRUE_RE = re.compile(
    r"(do not|don't|dont|do n't|never|no need to)\s+(check|evaluate|look at|consider)\s+any\s+(further|more|other|later)\s+rules?"
    r"|no further rules|stop checking|not check any further rules|skip (all )?(the )?(remaining|further|later) rules"
    r"|without (checking|evaluating|looking at|considering) any (further|more|other|later) rules?"
    r"|no (more|other|later) rules?\b|(further|more|other|later|remaining) rules (are|is|will be|get) (not|never) (checked|evaluated|looked at)"
    r"|nothing (further|else|more) is (checked|evaluated)|(do not|don't) check anything (further|else|more)")
STOP_FALSE_RE = re.compile(
    r"keep (on )?checking|continue checking|carry on checking|check(ing)? the rest|go on checking|keep evaluating"
    r"|continue (on )?(to|with) the (rest|remaining|next)|keep going"
    r"|(the )?(rest|remaining rules|other rules|later rules|rest of the rules) (are|is|will be|get) still (checked|evaluated)"
    r"|go on to check|still check the rest|continue to check")
FREEZE_RE = re.compile(r"\bfreez(e|es|ing)\b|\bfrozen\b")
FREEZE_NEG_BEFORE = re.compile(r"\b(?:don't|do not|dont|never|without|no|not|nor|shouldn't|should not|must not|mustn't|"
                               r"won't|will not|isn't|is not|need not|needn't|neither|rather than|instead of)"
                               r"(?:\s+(?:be|been|to|the|their|this|that|an?|account|any|its|it|actually|also|yet))*\s+$")


NEG_STOP_RE = re.compile(r"\b(?:do not|don't|dont|never|without)\s+(?:stop|skip|skipping|stopping)\b")
BARE_STOP_RE = re.compile(r"(?:,|\band|\bthen)\s+stop(?:\s+(?:here|there|now|at this rule|evaluating|looking))?\s*(?:[.;,]|$)")


def _freeze_said(low: str) -> bool:
    """True when some 'freeze'/'frozen' in the text is not negated ("don't freeze", "without freezing", "no freeze")."""
    for m in FREEZE_RE.finditer(low):
        if not FREEZE_NEG_BEFORE.search(low[max(0, m.start() - 40):m.start()]):
            return True
    return False

INTRO_RE = re.compile(
    r"(?:^|(?<=[\s,;:.]))(if|when|whenever|in case|provided that|as long as|for any (?:payment|event|transfer|transaction|one) (?:where|in which)|in any case where|any time)\b")


def _decision_word(w: str) -> str:
    if w.startswith("approv"):
        return "APPROVE"
    if w.startswith("hold") or w == "held":
        return "HOLD"
    return "DECLINE"


NEG_OUT_BEFORE = re.compile(r"\b(?:not|never|don't|do not|dont|rather than|instead of)\s+(?:as\s+)?(?:an?\s+)?$")
NEG_DECISION_RE = re.compile(r"(?:,\s*|;\s*|\band\s+|\bbut\s+)?\b(?:don't|do not|dont|never|not|rather than|instead of)\s+"
                             r"(?:approv\w*|hold\w*|held|declin\w*)(?:\s+(?:it|this|this one|the payment))?\b,?")


def extract_outcome(low: str):
    reason = None
    rspan = None
    for pat, code in REASONS:
        for m in re.finditer(r"\b" + pat + r"\b", low):
            if NEG_OUT_BEFORE.search(low[max(0, m.start() - 30):m.start()]):
                continue  # "not as mule activity", "rather than as card testing"
            if rspan is None or m.start() < rspan[0]:
                reason, rspan = code, (m.start(), m.end())
            break
    decs = [d for d in DECISION_RE.finditer(low) if not NEG_OUT_BEFORE.search(low[max(0, d.start() - 30):d.start()])]
    if not decs:
        raise CompileError("no decision")
    dmatch = None
    if rspan is not None:
        before = [d for d in decs if d.start() < rspan[0]]
        if before:
            dmatch = before[-1]
        else:
            dmatch = min(decs, key=lambda d: d.start() - rspan[1])
    else:
        dmatch = decs[0]
    decision = _decision_word(dmatch.group(1))
    if reason is None:
        raise CompileError("no reason")
    freeze = _freeze_said(low)
    if NEG_STOP_RE.search(low):
        stop = False
    elif STOP_TRUE_RE.search(low) or BARE_STOP_RE.search(low):
        stop = True
    elif STOP_FALSE_RE.search(low):
        stop = False
    else:
        stop = False
    if decision != "DECLINE":
        freeze = False
    return decision, reason, freeze, stop, dmatch, rspan


OUTCOME_STRIP = [
    r"(and\s+|,\s*)?(then\s+)?(do not|don't|dont|never)\s+(check|evaluate|look at|consider)\s+any\s+(further|more|other|later)\s+rules?",
    r"(and\s+|,\s*)?(then\s+)?(keep (on )?checking|continue checking|carry on checking|go on checking|keep evaluating)( the rest)?( of the rules)?",
    r"(and\s+|,\s*)?(also\s+)?freez(e|es|ing) (the|their|this|that) account",
    r"(and\s+|but\s+|,\s*|;\s*)?(do not|don't|dont|never|without) freez(e|es|ing) (the|their|this|that|any) account",
    r"(and\s+|but\s+|,\s*|;\s*)?(the|their|this) account (should|must|will|is to)? ?(not|never) be frozen",
    r"(and\s+|,\s*)?\(?no freeze\)?",
    r"(and\s+|,\s*|;\s*)?(then\s+)?(do not|don't|dont|never)\s+(stop|skip)( checking| evaluating)?( any of)?( the)? (other|remaining|further|later|rest)( of the)?( rules)?",
    r"(and\s+|,\s*|;\s*)(then\s+)?stop(\s+(here|there|now|at this rule|evaluating|looking))?\s*$",
    r"(and\s+|,\s*|;\s*)?(then\s+)?without (checking|evaluating|looking at|considering) any (further|more|other|later) rules?",
    r"(and\s+|,\s*|;\s*)?(then\s+)?(go on to check|continue to check|still check) the rest( of the rules)?",
    r"\bonce (that|this|it) (matches|is the case|happens)\b",
]


def _strip_outcome_tail(s: str) -> str:
    s = NEG_DECISION_RE.sub(" ", s)
    s = re.sub(r"(?:,\s*|\band\s+)?\bnot as (?:an? )?(?:" + "|".join(p for p, _ in REASONS) + r")\b", " ", s)
    prev = None
    while prev != s:
        prev = s
        for p in OUTCOME_STRIP:
            s = re.sub(p, " ", s)
        s = s.strip(" ,.;:")
    return s


def condition_span(low: str, dmatch, rspan) -> str:
    d0 = dmatch.start()
    r0 = rspan[0] if rspan else d0
    out_start = min(d0, r0)
    intro_before = None
    for m in INTRO_RE.finditer(low):
        if m.start() < out_start:
            pre = low[:m.start()].rstrip()
            if intro_before is None and (pre == "" or pre[-1] in ".,;:"):
                intro_before = m
        else:
            break
    if intro_before is not None:
        fz = FREEZE_RE.search(low, intro_before.end())
        if fz and fz.start() < out_start and re.search(r"\b(is|be|gets|get|are)\s+$", low[:fz.start()]):
            out_start = fz.start()
        cond = low[intro_before.end():out_start]
        cond = re.sub(r"[\s,;]*(?:and\s+)?(?:then\s+)?(?:it|this|this one|the payment|the event|the transaction|the transfer|"
                      r"this payment|this transfer|the account|their account)\s+(?:should|must|will|shall|is to|has to)?\s*"
                      r"(?:be|is|gets|get|are)?\s*$", "", cond)
        cond = re.sub(r"[\s,]*(then|treat it|mark it|count it|you should|we should|please|,)?[\s,]*$", "",
                      cond)
        cond = re.sub(r"[\s,]*\bthen\s*$", "", cond)
        return _strip_outcome_tail(cond)
    # outcome first: the condition follows an introducer after the outcome words
    for m in INTRO_RE.finditer(low):
        if m.start() > d0:
            rest = low[m.end():]
            # end of sentence
            sm = re.search(r"\.(\s+|$)", rest)
            cond = rest[:sm.start()] if sm else rest
            return _strip_outcome_tail(cond)
    # outcome in the middle: "Two things together mean we hold it ...: A, and B."
    tail_from = max(rspan[1] if rspan else d0, dmatch.end())
    colon = low.find(":", tail_from)
    if colon != -1:
        head0 = low[:out_start]
        rest = low[colon + 1:]
        sm = re.search(r"\.(\s+|$)", rest)
        cond = rest[:sm.start()] if sm else rest
        if re.search(r"\b(any one|any|at least one|one or more|either)\b", head0):
            return "any one of these: " + _strip_outcome_tail(cond)
        return "all of these: " + _strip_outcome_tail(cond)
    # no introducer: condition is the sentence(s) before the outcome sentence
    head = low[:out_start]
    head = re.sub(r"(in that case|in this case|when that happens|then|if so|if that is so)[\s,]*$", "",
                  head.strip(" ,.;:"))
    head = head.strip(" ,.;:")
    if head:
        return _strip_outcome_tail(head)
    raise CompileError("no condition")


# ======================================================================= values

ENUMS = {
    "rail": [(r"npsb", "NPSB"), (r"beftn", "BEFTN"), (r"rtgs", "RTGS"), (r"internal(ly)?", "INTERNAL")],
    "segment": [(r"students?", "STUDENT"), (r"salaried", "SALARIED"), (r"business(es)?", "BUSINESS"),
                (r"elderly", "ELDERLY"), (r"expat[\s_-]famil(y|ies)", "EXPAT_FAMILY"),
                (r"general", "GENERAL")],
    "age_band": [(r"(18|eighteen)\s*(-|to|through|and)\s*25", "18-25"), (r"26\s*(-|to|through|and)\s*35", "26-35"),
                 (r"36\s*(-|to|through|and)\s*45", "36-45"), (r"46\s*(-|to|through|and)\s*59", "46-59"),
                 (r"60\s*(\+|" + KW_OPEN + "om" + KW_CLOSE + r"|or (more|older|over|above)|and (over|older|above)|plus)",
                  "60+")],
    "entry_mode": [(r"online", "ONLINE"), (r"(point[\s-]of[\s-]sale|pos|in[\s-]store|in person)", "POS")],
    "verdict": [(r"fraud", "FRAUD"), (r"legit(imate)?", "LEGIT")],
}

KIND_WORDS = [
    (r"mfs cash[\s-]?outs?|cash[\s-]?outs?|mfs withdrawals?", "MFS_CASHOUT"),
    (r"card payments?|card transactions?|card purchases?|card charges?", "CARD_TXN"),
    (r"bill payments?|bills?", "BILL_PAY"),
    (r"salary credits?|salar(y|ies)", "SALARY_CREDIT"),
    (r"incoming remittances?|remittances?", "REMITTANCE_IN"),
    (r"analyst verdicts?", "ANALYST_VERDICT"),
    (r"beneficiary adds?|beneficiary additions?", "BENEFICIARY_ADD"),
    (r"password resets?", "PASSWORD_RESET"),
    (r"device changes?", "DEVICE_CHANGE"),
    (r"sim swaps?", "SIM_SWAP"),
    (r"log[\s-]?ins?|sign[\s-]?ins?|login attempts?", "LOGIN"),
    (r"transfers?", "TRANSFER"),
]
KIND_ALT = "|".join(f"(?:{p})" for p, _ in KIND_WORDS)


def kinds_in(text: str) -> set:
    found = set()
    t = text
    for pat, k in KIND_WORDS:
        if re.search(r"\b(" + pat + r")\b", t):
            found.add(k)
            t = re.sub(r"\b(" + pat + r")\b", " ", t)
    return found


class Ctx:
    """Placeholder tables for one rule."""

    def __init__(self):
        self.quotes: list[str] = []
        self.lists: list[list] = []
        self.parens: list[str] = []

    def q(self, i):
        return self.quotes[i]


Q_RE = re.compile(PH_OPEN + r"q(\d+)" + PH_CLOSE)
L_RE = re.compile(PH_OPEN + r"l(\d+)" + PH_CLOSE)
P_RE = re.compile(PH_OPEN + r"p(\d+)" + PH_CLOSE)

VALUE_ATOM = (r"(?:the (?:number|integer) -?\d+|the string " + PH_OPEN + r"q\d+" + PH_CLOSE + "|"
              + PH_OPEN + r"q\d+" + PH_CLOSE + r"|-?\d+(?:\s+(?:taka|tk|bdt|minutes?|days?|percent)\b)?|true|false|null|"
              r"npsb|beftn|rtgs|internal|online|pos|point[\s-]of[\s-]sale|"
              r"(?:(?:an?|the)\s+)?(?:elderly|students?|salaried|business|expat[\s_-]family|general)(?:\s+customers?)?|"
              r"fraud|legitimate|legit|"
              r"(?:18|26|36|46)\s*(?:-|to)\s*(?:25|35|45|59)|60\s*\+)")


def parse_value_atom(tok: str, ctx: Ctx):
    tok = tok.strip()
    m = re.fullmatch(r"the (?:number|integer) (-?\d+)", tok)
    if m:
        return int(m.group(1))
    m = re.fullmatch(r"(?:the string )?" + PH_OPEN + r"q(\d+)" + PH_CLOSE, tok)
    if m:
        return ctx.q(int(m.group(1)))
    m = re.fullmatch(r"(-?\d+)(?:\s+(?:taka|tk|bdt|minutes?|days?|percent))?", tok)
    if m:
        return int(m.group(1))
    if tok == "true":
        return True
    if tok == "false":
        return False
    if tok == "null":
        return None
    return ("enum", tok)


APPOS_END = (r"(?:,(?=\s*(?:is|are|was|were|has|have|had|reaches|reached|comes|came|totals?|adds?|exceeds?|equals|number|numbers|stands|amounts|went|go|goes|made|sent|got)\b))?")


def protect(cond: str, ctx: Ctx) -> str:
    s = " " + cond + " "
    s = s.replace("—", ":").replace("–", ":")
    # parentheticals
    def _p(m):
        ctx.parens.append(m.group(1))
        return f" {PH_OPEN}p{len(ctx.parens) - 1}{PH_CLOSE} "
    s = re.sub(r"\(([^()]*)\)", _p, s)
    s = re.sub(r"\bboth ends of the window (are )?included\b", " ", s)
    # "a card payment at a merchant outside "BD"" / "... at a merchant in "AE"": the merchant's country is a
    # separate condition (it was lost or read as the entry mode)
    _q = "(" + re.escape(PH_OPEN) + r"q\d+" + re.escape(PH_CLOSE) + ")"
    _at = r"\s(?:made |paid |done )?(?:at|with|to) an? (?:merchant|shop|store)\s+(?:that is |which is |that's |located |based |registered )?"
    s = re.sub(_at + r"(?:outside(?: of)?|whose country is not|not (?:located |based )?in|in a country other than)\s+" + _q,
               r" and the merchant's country is not \1 ", s)
    s = re.sub(_at + r"(?:whose country is|in|from)\s+" + _q, r" and the merchant's country is \1 ", s)
    s = re.sub(r"\bthe merchant is (?:located |based )?outside(?: of)?\s+" + _q, r"the merchant's country is not \1", s)
    # "a transfer to the account "X-77"", "to a payee at "Byte City Bank"", "a card payment at the merchant "M-55"",
    # "with the card "K-1"", "through the agent "AG-9"": name the field as its own condition
    s = re.sub(r"\s(?:sent |made |paid )?to (?:the |a )?(?:payee(?:'s)? )?account\s+" + _q, r" and the payee's account is \1 ", s)
    s = re.sub(r"\s(?:sent |made |paid )?to (?:the |a )?payee\s+(?:at|with|in|banking (?:at|with))\s+(?:the bank\s+)?" + _q,
               r" and the payee's bank is \1 ", s)
    s = re.sub(r"\s(?:made |paid |done )?(?:at|with|to) the merchant\s+" + _q, r" and the merchant is \1 ", s)
    s = re.sub(r"\s(?:made |paid |done )?(?:with|on|using) the card\s+" + _q, r" and the card is \1 ", s)
    s = re.sub(r"\s(?:made |paid |done )?(?:through|via|with|at) the agent\s+" + _q, r" and the agent is \1 ", s)
    # "the account had not been active for 180 days or more (before tonight)"
    s = re.sub(r"\b(the (?:account|customer)) (?:had|has) not been (?:active|used)\b", r"\1 has been inactive", s)
    s = re.sub(r"(\binactive for \d+ days?\s*(?:" + re.escape(OM) + "|" + re.escape(OL) + r")?)\s*before (?:tonight|this night|today)\b",
               r"\1", s)
    # "a bill payment for "GAMBLING" or "BETTING"", "a bill payment for "GAMBLING""
    s = re.sub(r"\bbill payment (?:is )?for\s+(" + _q[1:-1] + r"(?:\s*(?:,|or|,\s*or)\s*" + _q[1:-1] + r")*)",
               r"bill payment and the biller category is \1", s)
    # noun pairs joined by "or" that name one thing
    s = re.sub(r"\b(city|town)\s*(?:or|/)\s*(district|area|region)\b", r"\2", s)
    s = re.sub(r"\b(district|area)\s*(?:or|/)\s*(city|town)\b", r"\1", s)
    s = re.sub(r"\bwith both ends included\b", " ", s)
    # missing
    s = re.sub(r"\b(is|are|was)\s+(not|never)\s+(either\s+)?(missing|null)(\s+or\s+(is\s+)?(null|missing))?\b"
               r"|\b(is|are|was)\s+(present|provided|filled in)\b", f" {KW_OPEN}notmissing{KW_CLOSE} ", s)
    s = re.sub(r"\b(is|are|was)\s+(either\s+)?missing\s+or\s+(is\s+)?null\b", f" {KW_OPEN}ismissing{KW_CLOSE} ", s)
    s = re.sub(r"\b(is|are|was)\s+(either\s+)?null\s+or\s+missing\b", f" {KW_OPEN}ismissing{KW_CLOSE} ", s)
    # empty lists / groups
    s = re.sub(r"(?<!contains )\b(is\s+)?(one|any) of an empty list of values(,?\s*which is never true)?",
               f" {KW_OPEN}in{KW_CLOSE} {PH_OPEN}lempty{PH_CLOSE} ", s)
    s = re.sub(r"\b(is\s+)?none of an empty list of values(,?\s*which is always true)?",
               f" {KW_OPEN}notin{KW_CLOSE} {PH_OPEN}lempty{PH_CLOSE} ", s)
    s = re.sub(r"\bcontains any of (?:these,?\s*(?:ignoring case\s*)?:?\s*)?an empty list of (values|strings|words)(,?\s*ignoring case)?(,?\s*which is never true)?",
               f" {KW_OPEN}contains{KW_CLOSE} {PH_OPEN}lempty{PH_CLOSE} ", s)
    s = re.sub(r"\ball of an empty list of conditions( (are|is) (met|true))?(,?\s*which is always true)?",
               f" {KW_OPEN}true{KW_CLOSE} ", s)
    s = re.sub(r"\b(any one|at least one|any|one) of an empty list of conditions( (is|are) (met|true))?(,?\s*which is never true)?",
               f" {KW_OPEN}false{KW_CLOSE} ", s)
    # comparison phrases containing "or"
    s = re.sub(r"\b(?:more|greater|higher|larger|bigger) than or equal to\b|\b(?:equal to|the same as) or (?:more|greater|higher|larger|bigger) than\b", "at least", s)
    s = re.sub(r"\b(?:less|fewer|lower|smaller) than or equal to\b|\b(?:equal to|the same as) or (?:less|fewer|lower|smaller) than\b", "at most", s)
    # "N minutes ago or earlier" is N or more minutes ago
    s = re.sub(r"\bago,?\s+or (?:earlier|before|longer ago|further back)\b", f"ago {KW_OPEN}om{KW_CLOSE} ", s)
    s = re.sub(r"\bago,?\s+or (?:later|after|more recently|sooner)\b", f"ago {KW_OPEN}ol{KW_CLOSE} ", s)
    s = re.sub(r"\bor (less|fewer|lower|earlier|smaller|below|under)\b", f" {KW_OPEN}ol{KW_CLOSE} ", s)
    s = re.sub(r"\bor (more|greater|higher|larger|longer|older|above|bigger|over|later)\b", f" {KW_OPEN}om{KW_CLOSE} ", s)
    # contains any
    s = re.sub(r"\b(?:does not|doesn't|do not|don't|did not|didn't|never)\s+contain (at least one|any one|any) of (these|the following|the words|the strings|these words|these strings|the values)?\s*(words|strings|values|phrases)?\s*,?\s*(when |while )?(ignoring|ignores|regardless of|disregarding|not counting) (the )?(upper/lower |letter )?case\s*:?",
               f" {KW_OPEN}notcontains{KW_CLOSE} ", s)
    s = re.sub(r"\b(?:does not|doesn't|do not|don't|did not|didn't|never)\s+(?:contain|mention|include)\s+(?=" + PH_OPEN + r"q\d+)", f" {KW_OPEN}notcontains{KW_CLOSE} ", s)
    s = re.sub(r"\b(?:contains|mentions|includes)\s+(?=" + PH_OPEN + r"q\d+)", f" {KW_OPEN}contains{KW_CLOSE} ", s)
    s = re.sub(r"\bcontains? (at least one|any one|any) of (these|the following|the words|the strings|these words|these strings|the values)?\s*(words|strings|values|phrases)?\s*,?\s*(when |while )?(ignoring|ignores|regardless of|disregarding|not counting) (the )?(upper/lower |letter )?case\s*:?",
               f" {KW_OPEN}contains{KW_CLOSE} ", s)
    s = re.sub(r"\b(ignoring|regardless of) (the )?case,?\s*contains? (at least one|any one|any) of (these|the following)?\s*:?",
               f" {KW_OPEN}contains{KW_CLOSE} ", s)
    # value lists
    s = re.sub(r"\b(is|are|was|equals)\s+none of(\s+(these|the following|the values|these values))?\s*:?",
               f" {KW_OPEN}notin{KW_CLOSE} ", s)
    s = re.sub(r"\b(is|are|was|equals)\s+(not\s+)?(one|any) of(\s+(these|the following|the values|these values))?\s*:?",
               lambda m: f" {KW_OPEN}{'notin' if m.group(2) else 'in'}{KW_CLOSE} ", s)

    # an element ends at a separator or the end; "3 or more different accounts" after the list is a new clause
    atom_end = r"(?=\s*(?:,|;|\.|:|$)|\s+(?:or|and|then|hold|decline|approve)\b)"
    atom = r"(?:" + VALUE_ATOM + r")" + atom_end
    # "the rail is NPSB or RTGS", "sent by NPSB or RTGS", "the amount is 100 or 200 Taka": a spoken list of values
    last = r"(?:" + VALUE_ATOM + r")(?=\s*(?:,|;|\.|:|$)|\s+(?:and|then|hold|decline|approve)\b)"
    or_list = re.compile(r"\b(is|are|was|were|equals|by|via|through|using)\s+(not\s+)?(?:either\s+)?(?=(?:" + VALUE_ATOM
                         + r")(?:\s*,\s*(?:" + VALUE_ATOM + r"))*\s*,?\s+or\s+" + last + r")")

    def _or(m):
        kw = "notin" if m.group(2) else "in"
        verb = m.group(1) + " " if m.group(1) in ("by", "via", "through", "using") else ""
        return f" {verb}{KW_OPEN}{kw}{KW_CLOSE} "
    s = or_list.sub(_or, s)
    list_re = re.compile(
        r"(" + KW_OPEN + r"(?:in|notin|contains|notcontains)" + KW_CLOSE + r")\s+(" + atom + r"(?:\s*(?:,|;)\s*(?:(?:or|and)\s+)?" + atom + r"|\s+(?:or|and)\s+" + atom + r")*)")

    def _l(m):
        items = re.split(r"\s*(?:,|;)\s*(?:(?:or|and)\s+)?|\s+(?:or|and)\s+", m.group(2).strip())
        ctx.lists.append([parse_value_atom(x, ctx) for x in items if x.strip()])
        return f" {m.group(1)} {PH_OPEN}l{len(ctx.lists) - 1}{PH_CLOSE} "
    s = list_re.sub(_l, s)
    # appositive commas around "including this one" and window phrases; the closing comma is only part of the
    # appositive when the sentence goes on with its verb ("..., including this one, is 3 or more")
    cur = r"(?:this|the current|the present) (?:one|event|payment|transfer|transaction|cash[\s-]?out|card payment|bill payment)"
    s = re.sub(r",\s*((?:and )?(?:with )?" + cur + r" (?:also |too |itself )?(?:counting|counts|counted|included|is included|is counted)(?: too| as well)?)\s*" + APPOS_END,
               r" \1 ", s)
    s = re.sub(r",\s*((?:with|and) " + cur + r" (?:also )?(?:included|counted))\s*" + APPOS_END, r" \1 ", s)
    s = re.sub(r",\s*(?=whose (?:time|ts|timestamp)\b)", " ", s)
    s = re.sub(r",\s*((?:not counting|excluding|without counting|leaving out) (?:this|the current) (?:one|event|payment|transfer|transaction|cash[\s-]?out))\s*" + APPOS_END, r" \1 ", s)
    s = re.sub(r",\s*((?:including|counting|plus) (?:this|the current|the present) (?:one|event|payment|transfer|transaction|cash[\s-]?out|card payment|bill payment)(?: too| as well| itself)?|this one included|this one counts too)\s*" + APPOS_END,
               r" \1 ", s)
    s = re.sub(r",\s*((?:in|within|during|over|across) the (?:last |past |previous |preceding )?\d+ minutes?)", r" \1", s)
    s = re.sub(r"(\bbefore (?:this|the current|it)(?: one| event| payment| transfer| transaction| cash[\s-]?out| login)?),\s*(?=(?:including|counting|is|are|was|were|has|have|had|equals|comes|came|reaches|reached|totals?|adds)\b)",
               r"\1 ", s)
    # event-kind enumerations outside parentheses (nouns and verb phrases)
    art = r"(?:(?:an?|the)\s+)?"
    kalt = (KIND_ALT + r"|logged in|log(?:ged)? in|signed in|made (?:any )?(?:transfers?|logins?|card payments?|"
            r"bill payments?|(?:mfs )?cash[\s-]?outs?)|cashed out|transferred(?: money)?|paid bills?")
    # a kind word followed by its own attribute ("the bill is for ...", "the salary source") is not a kind
    not_attr = (r"\b(?!\s+(?:source|country|category|method|id|name|bank)\b)"
                r"(?!(?<=\bbill)\s+(?:is|was)\b)(?!(?<=\bsalary)\s+(?:is|was)\b)(?!(?<=\bremittance)\s+(?:is|was)\b)")
    kind_list = re.compile(r"\b" + art + r"(?:" + kalt + r")" + not_attr + r"(?:\s*(?:,\s*(?:(?:or|and)\s+)?|\s+(?:or|and)\s+)" + r"(?:an?\s+)?"
                           + r"(?:" + kalt + r")" + not_attr + r")+")

    def _k(m):
        ctx.parens.append(m.group(0))
        return f" {PH_OPEN}p{len(ctx.parens) - 1}{PH_CLOSE} "
    s = kind_list.sub(_k, s)
    # connectors
    s = re.sub(r"\bon top of (all |both )?(of )?(those|that|these|this|them|it)( two| three)?\b,?", " and ", s)
    s = re.sub(r"\b(in addition|additionally|as well as|and also|and on top)\b,?", " and ", s)
    s = re.sub(r"\band\s+and\b", " and ", s)
    # group openers
    num = r"(?:two|three|four|five|2|3|4|5)"
    s = re.sub(r"\b(it is|it's|it is also|it's also)\s+not\s+the\s+case\s+that\b", f" {KW_OPEN}not{KW_CLOSE} ", s)
    s = re.sub(r"\bnone of (these|the following)( " + num + r")?( things| conditions)?( (is|are) true| holds?| applies| happens)?\s*:",
               f" {KW_OPEN}none{KW_CLOSE} ", s)
    s = re.sub(r"\b(any one|any|at least one|one or more|either one|one) of (these|the following)( " + num + r")?( things| conditions)?( (is|are) true| holds?| applies| happens| is met)?\s*:",
               f" {KW_OPEN}any{KW_CLOSE} ", s)
    s = re.sub(r"\b(all|each|every one|both) of (these|the following)( " + num + r")?( things| conditions)?( (are|is) true| hold| apply| are met| come together| happen( together)?)?\s*:",
               f" {KW_OPEN}all{KW_CLOSE} ", s)
    s = re.sub(r"\b(all\s+)?(the\s+following\s+)?" + num + r" (things|conditions)( (are|all|both))?( (true|hold|apply|are met|come together|happen together|happen|line up|are all true))?( at once| together)?\s*:",
               f" {KW_OPEN}all{KW_CLOSE} ", s)
    s = re.sub(r"\ball of (these|the following)\b", f" {KW_OPEN}all{KW_CLOSE} ", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


# ======================================================================= grouping parser

SEP_TOKENS = {",", ";", "and", "or", ":"}


def tokenize(s: str) -> list[str]:
    return re.findall(r"[,;:]|[^\s,;:]+", s)


class Parser:
    def __init__(self, tokens, ctx):
        self.t = tokens
        self.i = 0
        self.ctx = ctx

    def peek(self, k=0):
        j = self.i + k
        return self.t[j] if j < len(self.t) else None

    def take(self):
        tok = self.peek()
        self.i += 1
        return tok

    def skip_commas(self):
        while self.peek() in (",", ";"):
            self.i += 1

    def parse_list(self, stop_at_end=True):
        """item (sep item)* with a single combinator."""
        items = [self.parse_item()]
        comb = None
        while self.peek() is not None:
            j = self.i
            saw = None
            while self.peek() in (",", ";", "and", "or", ":"):
                tok = self.take()
                if tok in ("and", "or"):
                    if saw and saw != tok:
                        raise CompileError("mixed and/or")
                    saw = tok
            if self.peek() is None:
                break
            if saw:
                if comb and comb != saw:
                    raise CompileError("mixed and/or at one level")
                comb = saw
            items.append(self.parse_item())
        if len(items) == 1:
            return items[0]
        return {"any" if comb == "or" else "all": items}

    def parse_item(self):
        self.skip_commas()
        tok = self.peek()
        if tok is None:
            raise CompileError("empty item")
        if tok == f"{KW_OPEN}not{KW_CLOSE}":
            self.take()
            return {"not": self.parse_item()}
        if tok == f"{KW_OPEN}true{KW_CLOSE}":
            self.take()
            return {"all": []}
        if tok == f"{KW_OPEN}false{KW_CLOSE}":
            self.take()
            return {"any": []}
        if tok in (f"{KW_OPEN}all{KW_CLOSE}", f"{KW_OPEN}any{KW_CLOSE}", f"{KW_OPEN}none{KW_CLOSE}"):
            self.take()
            sub = self.parse_list()
            kind = tok[1:-1]
            if kind == "none":
                inner = sub if ("any" in sub or "all" in sub) else {"any": [sub]}
                if "all" in inner:
                    inner = {"any": inner["all"]}
                return {"not": inner}
            if "all" in sub or "any" in sub:
                children = sub.get("all", sub.get("any"))
                # a list opener fixes the combinator, whatever separator was spoken
                if ("any" in sub and kind == "all") or ("all" in sub and kind == "any"):
                    if not self._is_group_list(sub):
                        pass
                return {kind: children}
            return {kind: [sub]}
        if tok == "both":
            self.take()
            a = self.parse_item()
            self._expect("and")
            b = self.parse_item()
            return {"all": [a, b]}
        if tok == "either":
            self.take()
            items = [self.parse_item()]
            while True:
                self.skip_commas()
                if self.peek() == "or":
                    self.take()
                    items.append(self.parse_item())
                    break
                nxt = self.peek()
                if nxt is None or nxt in ("and",):
                    break
                items.append(self.parse_item())
            return {"any": items}
        return self.parse_leaf()

    def _is_group_list(self, sub):
        return True

    def _expect(self, word):
        self.skip_commas()
        if self.peek() != word:
            raise CompileError(f"expected {word}")
        self.take()

    def parse_leaf(self):
        words = []
        while self.peek() is not None and self.peek() not in SEP_TOKENS:
            words.append(self.take())
        if not words:
            raise CompileError("empty leaf")
        return compile_leaf(" ".join(words), self.ctx)


# ======================================================================= leaves

NUM = r"(-?\d+)"
OL = KW_OPEN + "ol" + KW_CLOSE
OM = KW_OPEN + "om" + KW_CLOSE


def _expand(text: str, ctx: Ctx) -> str:
    """Text with parentheticals put back (for keyword detection)."""
    return P_RE.sub(lambda m: " " + ctx.parens[int(m.group(1))] + " ", text)


def _find_window(text: str):
    pats = [
        r"\b(?:in|within|during|over|across|for)?\s*the\s+(?:last\s+|past\s+|previous\s+|preceding\s+|prior\s+)?(\d+)\s+minutes?\s+(?:before|prior to|leading up to|preceding|ahead of|up to)\b(?:\s+(?:this|the|it|that)\b(?:\s+(?:one|event|payment|transfer|transaction|cash[\s-]?out|login|attempt|card payment|bill payment|current one|current event|request))?)?",
        r"\b(?:in|within|during|over|across|for)\s+the\s+(?:last|past|previous|preceding|prior)\s+(\d+)\s+minutes?\b",
        r"\b(?:in|within|during|over|across|for)?\s*(?:the|a)\s+(\d+)[\s-]minutes?\s+(?:window|period|span|interval)\s+(?:before|prior to|leading up to|preceding|up to|ending (?:at|with))\b(?:\\s+(?:this|the|it|that)\\b(?:\\s+(?:one|event|payment|transfer|transaction|cash[\\s-]?out|login|attempt|card payment|bill payment|current one|current event|request))?)?",
        r"\bfrom\s+(\d+)\s+minutes?\s+before\s+(?:this|it|the current)(?:\s+(?:one|event|payment|transfer|transaction))?\s+(?:up\s+)?(?:to|until|till)\s+(?:this|it|now|the current)(?:\s+(?:one|event|payment|transfer|transaction))?\b",
    ]
    for p in pats:
        m = re.search(p, text)
        if m:
            return int(m.group(1)), text[:m.start()] + f" {KW_OPEN}win{KW_CLOSE} " + text[m.end():]
    return None, text


INCLUDE_RE = re.compile(
    r"(including (this|the current|the present) (one|event|payment|transfer|transaction|cash[\s-]?out)"
    r"|(this|the current) (one|event|payment|transfer|transaction|cash[\s-]?out)( itself)? (also |too )?(counts|counting|counted|included|is included|is counted)"
    r"|counting (this|the current) (one|event|payment|transfer|transaction|cash[\s-]?out)"
    r"|(this|the current) (one|event|payment|transfer|transaction|cash[\s-]?out) included"
    r"|and this (one|event|payment|transfer|transaction|cash[\s-]?out)"
    r"|this (one|event|payment|transfer|transaction|cash[\s-]?out) as well"
    r"|plus this (one|event|payment|transfer|transaction|cash[\s-]?out)"
    r"|including the current|including this|this one included|this one counts|also counts|counts too|as well as this)")
EXCLUDE_RE = re.compile(r"not counting (?:this|the current)|excluding (?:this|the current)|without counting (?:this|the current)|leaving out (?:this|the current)|this one (does not|doesn't) count|without this one")


def _operator(text: str, ctx: Ctx):
    """Find (op, value, rest_text). Returns op None if no comparison."""
    t = text
    m = re.search(KW_OPEN + r"ismissing" + KW_CLOSE, t)
    if m:
        return "is_missing", None, t[:m.start()] + " " + t[m.end():]
    m = re.search(KW_OPEN + r"notmissing" + KW_CLOSE, t)
    if m:
        return "not_missing", None, t[:m.start()] + " " + t[m.end():]
    m = re.search(KW_OPEN + r"notcontains" + KW_CLOSE + r"\s*(?:" + PH_OPEN + r"l(\d+|empty)" + PH_CLOSE + r"|(.+)$)", t)
    if m:
        if m.group(1) is not None:
            lst = [] if m.group(1) == "empty" else ctx.lists[int(m.group(1))]
        else:
            lst = [parse_value_atom(m.group(2).strip(), ctx)]
        return "not_contains", lst, t[:m.start()] + " " + (t[m.end():] if m.group(1) is not None else "")
    m = re.search(KW_OPEN + r"(in|notin|contains)" + KW_CLOSE + r"\s*" + PH_OPEN + r"l(\d+|empty)" + PH_CLOSE, t)
    if m:
        op = {"in": "in", "notin": "not_in", "contains": "contains_any"}[m.group(1)]
        lst = [] if m.group(2) == "empty" else ctx.lists[int(m.group(2))]
        return op, lst, t[:m.start()] + " " + t[m.end():]
    m = re.search(KW_OPEN + r"(in|notin|contains)" + KW_CLOSE + r"\s*(.+)$", t)
    if m:  # single unprotected value
        op = {"in": "in", "notin": "not_in", "contains": "contains_any"}[m.group(1)]
        return op, [parse_value_atom(m.group(2), ctx)], t[:m.start()]
    # numeric comparisons
    num_tail = r"(?:\s+(?:taka|tk|bdt|minutes?|mins?|times?|days?|hours?|o'clock|percent|per cent|%|ago|old|payments?|transfers?|logins?|attempts?|cash[\s-]?outs?|events?|people|customers?|devices?|agents?|accounts?|senders?|different|distinct|or so|full|whole))*"
    pats = [
        (r"\b(?:is |are |was |were )?not (?:more than|greater than|higher than|larger than|bigger than|over|above)\s+(?:the (?:number|integer) )?" + NUM, "lte"),
        (r"\b(?:is |are |was |were )?not (?:less than|fewer than|lower than|smaller than|under|below)\s+(?:the (?:number|integer) )?" + NUM, "gte"),
        (r"\b(?:does not|doesn't|do not|don't|did not|didn't) (?:exceed|go over|go above|top)\s+(?:the (?:number|integer) )?" + NUM, "lte"),
        (r"\b(?:does not|doesn't|do not|don't|did not|didn't) (?:reach|hit|meet)\s+(?:the (?:number|integer) )?" + NUM, "lt"),
        (r"\b(?:reach(?:es|ed)?|hits?|meets?)\s+(?:the (?:number|integer) )?" + NUM, "gte"),
        (r"(?:the (?:number|integer) )?" + NUM + num_tail + r"\s*" + OL, "lte"),
        (r"(?:the (?:number|integer) )?" + NUM + num_tail + r"\s*" + OM, "gte"),
        (r"\b(?:is |are |was |were |has been |have been |of |made |sent |had )?(?:at least|no less than|not less than|no fewer than|not fewer than|a minimum of|minimum of)\s+(?:the (?:number|integer) )?" + NUM, "gte"),
        (r"\b(?:is |are |was |were |of )?(?:at most|no more than|not more than|a maximum of|maximum of|no greater than|not greater than|no higher than)\s+(?:the (?:number|integer) )?" + NUM, "lte"),
        (r"\b(?:is |are |was |were |of )?(?:more than|greater than|higher than|larger than|bigger than|older than|over|above|exceeds?|exceeding)\s+(?:the (?:number|integer) )?" + NUM, "gt"),
        (r"\b(?:is |are |was |were |of )?(?:less than|fewer than|lower than|smaller than|younger than|newer than|under|below)\s+(?:the (?:number|integer) )?" + NUM, "lt"),
    ]
    for p, op in pats:
        m = re.search(p, t)
        if m:
            after = t[m.end():]
            if re.search(r"\b(?:the|a|an|their|its)\s+\w+(?:'s)?\s+(?:\w+\s+)?(?:is|are|was|were)\b", after) and \
                    not re.search(r"\bwhose\b|\bwhere\b|\bwhich\b|\bthat\b|\bwhen\b", after):
                raise CompileError(f"a second clause follows the comparison: {t}")
            return op, int(m.group(1)), t[:m.start()] + f" {KW_OPEN}val{KW_CLOSE} " + t[m.end():]
    # neq / eq with a value atom
    m = re.search(r"\b(?:is|was|are)\s+(?:not equal to|not the same as|different from|something other than|anything other than|other than)\s+(" + VALUE_ATOM + r")\s*$", t) \
        or re.search(r"\b(?:does not|doesn't|do not|don't) (?:equal|match)\s+(" + VALUE_ATOM + r")\s*$", t)
    if m:
        return "neq", parse_value_atom(m.group(1), ctx), t[:m.start()]
    m = re.search(r"\b(?:is|was|are|were)\s+not\s+(?:in the (?:category|categories|merchant category|biller category)\s+)?(" + PH_OPEN + r"q\d+" + PH_CLOSE + r"|the string " + PH_OPEN + r"q\d+" + PH_CLOSE + r")\s*$", t)
    if m:
        return "neq", parse_value_atom(m.group(1), ctx), t[:m.start()]
    m = re.search(r"\b(?:is|was|are)\s+not\s+(?:exactly\s+)?(?:the (?:number|integer) )?" + NUM + num_tail + r"\s*$", t)
    if m:
        return "neq", int(m.group(1)), t[:m.start()]
    # "the merchant sells something other than "X"", "the merchant is in a country other than "BD""
    m = re.search(r"\b(?:sells?|sold|deals? in)\s+(?:something other than|anything other than)\s+(" + VALUE_ATOM + r")\s*$", t) \
        or re.search(r"\b(?:is|was)\s+(?:in|from|based in|located in)\s+a country other than\s+(" + VALUE_ATOM + r")\s*$", t)
    if m:
        return "neq", parse_value_atom(m.group(1), ctx), t[:m.start()]
    # "the merchant sells "JEWELRY"", "the merchant is based in "AE"", "the bill is for "GAS""
    q = r"(" + PH_OPEN + r"q\d+" + PH_CLOSE + r")\s*$"
    m = re.search(r"\b(?:sells?|sold|deals? in)\s+" + q, t) \
        or re.search(r"\b(?:is|was)\s+(?:based|located)\s+in\s+" + q, t) \
        or re.search(r"\bmerchant (?:is|was)\s+(?:in|from)\s+" + q, t) \
        or re.search(r"\bbill(?: payment)? (?:is|was)\s+for\s+(?:an?\s+)?" + q, t)
    if m:
        return "eq", parse_value_atom(m.group(1), ctx), t[:m.start()]
    m = re.search(r"\b(?:done|made|carried out|performed|reset|happened)\s+(?:by|via|through|using|with|over)\s+(" + VALUE_ATOM + r")\s*$", t) \
        or re.search(r"\b(?:happened|happens|took place|takes place|was made|is made|was done|is done)\s+(?:in|at|from)\s+(" + PH_OPEN + r"q\d+" + PH_CLOSE + r")\s*$", t) \
        or re.search(r"\b(?:in|of|under|from) the (?:category|categories|merchant category|biller category)\s+(" + PH_OPEN + r"q\d+" + PH_CLOSE + r")\s*$", t)
    if m:
        return "eq", parse_value_atom(m.group(1), ctx), t[:m.start()]
    m = re.search(r"\b(?:is|was|are)\s+(?:equal to|exactly|the same as|set to)\s+(" + VALUE_ATOM + r")\s*$", t) \
        or re.search(r"\b(?:equals?|matches|reads|says)\s+(?:exactly\s+)?(" + VALUE_ATOM + r")\s*$", t) \
        or re.search(r"\b(?:is|was|are|were)\s+(" + VALUE_ATOM + r")\s*$", t)
    if m:
        return "eq", parse_value_atom(m.group(1), ctx), t[:m.start()]
    return None, None, t


def _key_of(text: str):
    if re.search(r"\b(same|this|that|the) card\b|\bcard'?s?\b(?! payments?| transactions?| purchases?)", text) and \
            re.search(r"\bsame card\b|\bthis card\b|\bthe card\b|\bwith the card\b|\bon the card\b", text):
        return "card"
    if re.search(r"\b(same|this|that|the) device\b|\bon (the|this) device\b", text):
        return "device"
    if re.search(r"\b(same|this|that|the) (payee|recipient|receiving|beneficiary|destination)\b|\bpayee'?s? account\b|\bto (the|this) payee\b", text):
        return "payee"
    if re.search(r"\b(same|this|that|the|their|its|own) account\b|\bfrom the account\b", text):
        return "account"
    if re.search(r"\b(same|this|that|the) customer\b|\bthey\b|\bthe customer'?s\b|\bcustomer\b", text):
        return "customer"
    return None


def _feature(text: str, ctx: Ctx, window):
    """Map a history phrase to a feature keyword. Returns name or None or 'UNKNOWN'."""
    full = _expand(text, ctx)
    kinds = kinds_in(full)
    filt = None
    if re.search(r"\bfail(ed|s|ing|ure|ures)?\b|\bunsuccessful\b|\bwrong password\b|\bdid not (work|succeed)\b|\bdidn't (work|succeed)\b", full):
        filt = "failed"
        kinds.add("LOGIN")
    elif re.search(r"\bsuccessful(ly)?\b|\bsucceeded\b|\bworked\b", full) and re.search(r"log", full):
        filt = "success"
        kinds.add("LOGIN")
    if re.search(r"\blog(ged)? ?in\b|\bsigned in\b", full):
        kinds.add("LOGIN")
    if re.search(r"\bsim\b.*\b(swap|swapped|replaced|changed)\b|\b(swap|swapped|replaced|changed)\b.*\bsim\b", full):
        kinds.add("SIM_SWAP")
    if re.search(r"\bpassword\b.*\breset\b|\breset\b.*\bpassword\b", full):
        kinds.add("PASSWORD_RESET")
    if re.search(r"\bdevice change|\bchanged (their |the )?device|\bmoved (the account |their account )?(from .* )?to a new device|\bnew device\b|\bswitched devices?\b|\bdevice\b.*\b(changed|moved|switched) to\b"
                 r"|\bdevices? (was |were |has been |had been |got )?(changed|switched|replaced)\b|\bchanged devices?\b", full):
        kinds.add("DEVICE_CHANGE")
    if re.search(r"\boutgoing payments?\b", full) and not kinds & {"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"}:
        kinds |= {"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"}
    if re.search(r"\bcashed out\b|\bcash out\b", full):
        kinds.add("MFS_CASHOUT")
    if "DEVICE_CHANGE" in kinds and re.search(r"\bnew device\b", full) and len(kinds) > 1:
        kinds.discard("LOGIN") if filt is None else None

    if re.search(r"\b(largest|biggest|highest|maximum|max|single largest|largest single)\b", full):
        measure = "max"
    elif re.search(r"\b(different|distinct|separate|unique)\b", full):
        measure = "distinct"
    elif (re.search(r"\b(total|sum|combined|in all|altogether|add(ed)? up|adds up|summed|together)\b", full) and
          re.search(r"\bamounts?\b|\btaka\b|\bsum\b|\btotal\b", full)) or \
            re.search(r"\b(sent|paid|spent|moved|transferred|cashed)( out)?\s+-?\d+\s*(taka|tk|bdt)\b", full):
        measure = "sum"
    elif re.search(r"\bmemo\b|\bnote\b|\bmessage\b|\bmethod\b|\breset (was |were )?(done|made|carried out|performed) (by|via|through|using|over)\b|\bhow .* reset\b|\bwhich device\b|\bdevice\b.*\b(moved|switched|changed) to\b|\bnew device (id|was|is)\b|\bthe new device\b", full) and \
            re.search(r"\b(latest|last|most recent|most recently|previous|prior|newest|earlier)\b", full) and window is None:
        measure = "latest"
    elif re.search(r"\bminutes?\b", full) and window is None and re.search(
            r"\b(since|ago|passed|elapsed|gone by|have passed|has passed|how long)\b", full):
        measure = "since"
    else:
        measure = "count"

    # distinct target -> fix the key
    key = None
    dfield = None
    if measure == "distinct":
        if re.search(r"\bagents?\b", full):
            dfield, key = "agent_id", "account"
        elif re.search(r"\b(different|distinct|separate|unique) (customers|people|persons|users)\b|\bcustomers\b|\bpeople\b", full):
            dfield, key = "customer.id", "device"
        elif re.search(r"\b(different|distinct|separate|unique) devices\b|\bdevices\b", full):
            dfield, key = "device_id", "customer"
        elif re.search(r"\b(sender|sending|source|paying|payer|different) accounts?\b|\bsenders\b|\bpayers\b|\baccounts\b", full):
            dfield, key = "account_id", "payee"
    else:
        key = _key_of(re.sub(r"\b(new|old) device\b", " ", full))
        if measure in ("latest", "since") and kinds == {"DEVICE_CHANGE"}:
            key = "customer"  # "the device the customer changed to" / "the device was changed" name the change, not the key
        if "CARD_TXN" in kinds and re.search(r"\bcard\b(?! payments?| transactions?| purchases?| charges?)", full):
            key = "card"

    if getattr(ctx, "filt", None) and measure == "count":
        filt = ctx.filt
    if re.search(r"\bnever paid\b|\bnew payees?\b|\bnot paid before\b|\bfirst time\b|\bhas never paid\b|\bhad never paid\b|\bfirst[\s_]seen\b", full) and measure == "sum":
        filt = "new_payee"

    inc = bool(INCLUDE_RE.search(full)) and not EXCLUDE_RE.search(full)

    cands = []
    for name, sp in SPECS.items():
        if sp.measure != measure:
            continue
        if kinds and set(sp.kinds) != kinds:
            continue
        if (sp.window or None) != window:
            continue
        if sp.filt != filt:
            continue
        if measure == "distinct" and dfield and sp.field != dfield:
            continue
        cands.append((name, sp))
    if not cands:
        return "UNKNOWN"
    if len(cands) > 1 and key:
        k2 = [c for c in cands if c[1].key == key]
        if k2:
            cands = k2
    if len(cands) > 1:
        k3 = [c for c in cands if c[1].include_current == inc]
        if k3:
            cands = k3
    if len(cands) > 1:
        return "AMBIG"
    name, sp = cands[0]
    # the text says whether this event counts; a feature that counts it the other way is a different quantity
    if (inc and not sp.include_current) or (EXCLUDE_RE.search(full) and sp.include_current):
        return "UNKNOWN"
    if key and sp.key != key and measure != "distinct":
        # e.g. failed logins of the same device vs of the customer
        alt = [n for n, s in SPECS.items() if s.measure == measure and set(s.kinds) == set(sp.kinds)
               and s.window == sp.window and s.filt == sp.filt and s.key == key]
        if alt:
            return alt[0]
        if key in ("card", "device", "payee"):
            return "UNKNOWN"
    return name


def _enum_value(fact, raw):
    """Map an ('enum', words) value to the published enum for that fact."""
    field = fact.split(".")[-1]
    table = ENUMS.get(field)
    if field == "type":
        for pat, k in KIND_WORDS:
            if re.fullmatch(r"(an?\s+)?(" + pat + r")", raw):
                return k
    if table:
        for pat, v in table:
            if re.fullmatch(r"(an?\s+|the\s+)?(" + pat + r")(\s+(customers?|ones?|transfers?|rail))?", raw):
                return v
    return raw.upper()


def _fix_value(fact, v):
    if isinstance(v, tuple) and v and v[0] == "enum":
        return _enum_value(fact, v[1])
    if isinstance(v, list):
        return [_fix_value(fact, x) for x in v]
    return v


def _event_field(subj: str, full: str, op, value):
    """Map a plain-event phrase to an event.* keyword (or built-in)."""
    s = full
    has_str = isinstance(value, str) or (isinstance(value, list) and any(isinstance(x, str) for x in value))
    if re.search(r"\bmemo\b|\bnote\b|\bmessage\b|\bremarks?\b|\breference text\b|\bfree text\b", s):
        return "event.memo"
    if re.search(r"\bconfirmed\b.*\bfraud|\bfraudster\b", s):
        return "counterparty.confirmed_fraud"
    if re.search(r"\bbeneficiary\b|\bsaved (the )?payee\b|\badded (this|the) payee\b|\bsaved (it|them|this payee)\b", s) and re.search(r"\bminutes?\b", s):
        return "counterparty.mins_since_beneficiary_add"
    if re.search(r"\bfirst paid\b|\bfirst (sent|paid) (money )?to\b|\bfirst payment to\b|\bfirst (seen|appeared|showed up|known|used|recorded)\b", s) and re.search(r"\bdays?\b", s):
        return "counterparty.first_seen_days"
    if re.search(r"\bnever (paid|sent|transferred)\b|\bnew payee\b|\bpayee (is|being|was) (not )?new\b|\bis the payee new\b|\bnot paid (them|this payee|before)\b|\bhas not paid\b|\bhasn't paid\b|\bfirst time\b(?!.*\b(?:device|card|login|logged|merchant|seen|agent|biller|location|city|district)\b)", s):
        return "counterparty.is_new"
    if re.search(r"\bper ?cent\b|%|\bpercentage\b", s) and re.search(r"\bmonthly\b|\baverage\b", s):
        return "txn.amount_pct_of_monthly_avg"
    if re.search(r"\bbalance\b|\bcould still spend\b|\bcan still spend\b|\bavailable\b|\bleft to spend\b", s):
        return "account.balance"
    if re.search(r"\bhour\b|\bo'clock\b", s) and not re.search(
            r"\bminutes?\b|\bago\b|\btimes\b|\b(?:last|past|previous|within)\b|\bhours\b|\bhour before\b", s):
        return "txn.hour"
    if re.search(r"\bhome\b|\busual (city|district|place|location)\b", s):
        if has_str:
            return "event.customer.home_geo"
        return "txn.geo_is_home"
    if re.search(r"\baverage monthly\b|\bmonthly average\b|\bavg monthly\b|\bmonthly outgoing\b", s):
        return "event.customer.avg_monthly_out"
    if re.search(r"\bage band\b|\baged\b|\bage group\b|\bage bracket\b|\bage\b(?! of the account)", s) and not re.search(r"\baccount age\b|\baccount'?s? age\b|\bopened\b", s):
        return "event.customer.age_band"
    if re.search(r"\bsegment\b", s) or (op in ("eq", "neq", "in", "not_in") and _is_enum_of(value, "segment")):
        return "event.customer.segment"
    if re.search(r"\bopened\b|\baccount age\b|\baccount'?s? age\b|\baccount is .* days old\b|\bdays old\b|\bdays since the (customer'?s? )?account\b|\baccount (is|was) (older|younger|newer) than\b|\baccount (is|was)\s+\S*val\S*\s+days?\b|\b(been )?open for\b", s):
        return "event.customer.account_age_days"
    if re.search(r"\blast active\b|\binactive\b|\blast activity\b|\bsince .* active\b|\bdormant for\b|\bwas last seen\b", s):
        return "event.customer.last_active_days"
    if re.search(r"\brail\b|\bsent by\b|\bsent (over|via|through|on)\b|\bover (npsb|beftn|rtgs)\b|\bvia (npsb|beftn|rtgs)\b", s) or \
            (op in ("eq", "neq", "in", "not_in") and _is_enum_of(value, "rail")):
        return "event.rail"
    if re.search(r"\bentry mode\b|\bonline\b|\bpoint[\s-]of[\s-]sale\b|\bpos\b|\bin person\b|\bin[\s-]store\b", s):
        return "event.entry_mode"
    if re.search(r"\bmerchant\b", s):
        if re.search(r"\bcountry\b|\bbased\b|\blocated\b", s):
            return "event.merchant.country"
        if re.search(r"\bcategory\b|\bsells?\b|\bsold\b|\bdeals? in\b|\bkind of\b|\btype of\b|\bbusiness\b", s):
            return "event.merchant.category"
        if re.search(r"\bmerchant (?:is|was) (?:in|from)\b", s):
            return "event.merchant.country"
        return "event.merchant.id"
    if re.search(r"\bbill(er)?\b", s):
        return "event.biller_category"
    if re.search(r"\bagent\b", s):
        return "event.agent_id"
    if re.search(r"\bsource country\b|\bcame from\b|\bsent from\b|\bcountry\b", s) and re.search(r"\bremittance\b|\bcountry\b", s):
        return "event.source_country"
    if re.search(r"\bsalary\b|\bemployer\b|\bpaid the salary\b|\bsource\b", s):
        return "event.source"
    if has_str and re.search(r"\b(customer'?s?|their|own|the sender'?s?) account\b|\baccount at byte city bank\b", s) \
            and not re.search(r"\bpayee\b|\bcounterparty\b|\breceiv", s):
        return "event.account_id"
    if re.search(r"\bpayee'?s? bank\b|\bbank of the payee\b|\breceiving bank\b|\bpayee .*\bbank\b|\bbank\b", s):
        return "event.counterparty.bank"
    if re.search(r"\bpayee'?s? name\b|\bname of the payee\b|\bpayee is (called|named)\b|\bname\b", s):
        return "event.counterparty.name"
    if re.search(r"\bpayee'?s? account\b|\bpayee account\b|\breceiving account\b|\bdestination account\b", s):
        return "event.counterparty.account_id"
    if re.search(r"\bcard\b", s) and (has_str or value == []):
        return "event.card_id"
    if re.search(r"\bdevice\b", s) and (has_str or value == []):
        return "event.device_id"
    if re.search(r"\b(city|district|place|location|geo|area|region|made from|made in|happened in|from where)\b", s):
        return "event.geo"
    if re.search(r"\bamount\b|\btaka\b|\bsum of the payment\b|\bpayment is for\b|\bfor \S+ taka\b", s):
        return "event.amount"
    if re.search(r"\bcustomer'?s? id\b|\bcustomer id\b|\bcustomer identifier\b", s):
        return "event.customer.id"
    if re.search(r"\baccount id\b|\baccount number\b|\bown account\b", s) or \
            (has_str and re.search(r"^\s*(the|this|their|the customer'?s?) account\b", s)):
        return "event.account_id"
    if re.search(r"\bevent type\b|\btype of (event|payment)\b|\bkind of (event|payment)\b", s):
        return "event.type"
    if re.search(r"\bverdict\b", s):
        return "event.verdict"
    if re.search(r"\bmethod\b", s):
        return "event.method"
    return None


def _is_enum_of(value, field):
    vals = value if isinstance(value, list) else [value]
    ok = False
    for v in vals:
        if isinstance(v, tuple) and v and v[0] == "enum":
            for pat, _ in ENUMS.get(field, []):
                if re.fullmatch(r"(an?\s+|the\s+)?(" + pat + r")(\s+\w+)?", v[1]):
                    ok = True
    return ok


ASSERTIONS = [
    # (regex on the leaf, fact, value)
    (r"\b(it'?s|it is|this is|the event is|the payment is|is) (an? )?(transfer|mfs cash[\s-]?out|cash[\s-]?out|card payment|bill payment)\b(?! (to|of|from|for|made|sent|worth))", "event.type", None),
]


FILTER_SMALL = re.compile(r"\b(?:of|for|worth|each of)?\s*(?:(?:at most|no more than|not more than)\s+100(?!\d)(?:\s*taka)?|(?<!\d)100\s*(?:taka)?\s*" + KW_OPEN + "ol" + KW_CLOSE + ")")
FILTER_BIG = re.compile(r"\b(?:of|for|worth|each of)?\s*(?:(?:at least|no less than|not less than)\s+10000(?!\d)(?:\s*taka)?|(?<!\d)10000\s*(?:taka)?\s*" + KW_OPEN + "om" + KW_CLOSE + ")")
CMP_COUNT = re.compile(KW_OPEN + r"(?:ol|om)" + KW_CLOSE + r"|\b(?:at least|at most|no more than|no less than|not more than|not less than|more than|less than|fewer than|greater than)\b")


def _filters(t: str):
    filt = None
    if len(CMP_COUNT.findall(t)) >= 2:
        m = FILTER_SMALL.search(t)
        if m and re.search(r"card", t):
            return "small_card", t[:m.start()] + " " + t[m.end():]
        m = FILTER_BIG.search(t)
        if m:
            return "big", t[:m.start()] + " " + t[m.end():]
    return filt, t


def _kind_list(text: str):
    """'a transfer or an MFS cash-out' -> ['TRANSFER', 'MFS_CASHOUT'] (None if anything else is said)."""
    out, pos = [], 0
    for m in re.finditer(KIND_ALT, text):
        gap = text[pos:m.start()]
        if not re.fullmatch(r"[\s,;]*(?:(?:or|and)\s+)?(?:(?:an?|the)\s+)?", gap):
            return None
        for pat, code in KIND_WORDS:
            if re.fullmatch(pat, m.group(0)):
                out.append(code)
                break
        pos = m.end()
    if not out or not re.fullmatch(r"[\s,;.]*", text[pos:]):
        return None
    return out


TYPE_SUBJ = (r"(?:it|this|this one|this event|this payment|the event|the payment|the transaction|the event type|"
             r"the type of (?:the )?(?:event|payment|transaction)|the kind of (?:event|payment))")


def _exclusive_to(fact: str, kind: str) -> bool:
    """True when the fact only ever has a value on events of this kind (so naming the kind adds nothing)."""
    if kind == "TRANSFER":
        return fact.startswith(("counterparty.", "event.counterparty.")) or fact == "event.rail"
    if kind == "CARD_TXN":
        if fact.startswith("f.") and fact in SPECS and SPECS[fact].key == "card":
            return True
        return fact in ("event.entry_mode", "event.card_id") or fact.startswith("event.merchant.")
    if kind == "BILL_PAY":
        return fact == "event.biller_category"
    if kind == "MFS_CASHOUT":
        return fact == "event.agent_id"
    return False


def _leaf_facts(cond, out):
    if "fact" in cond:
        out.append(cond["fact"])
    for k in ("all", "any"):
        for c in cond.get(k, []):
            _leaf_facts(c, out)
    if "not" in cond:
        _leaf_facts(cond["not"], out)
    return out


NEG_RE = re.compile(r"\b(not|never|isn't|wasn't|aren't|weren't|doesn't|didn't|hasn't|haven't|hadn't)\b")
NEG_CMP_RE = re.compile(
    r"\b(?:not|never) (?:more|greater|higher|larger|bigger|less|fewer|lower|smaller) than\b"
    r"|\bnot (?:over|above|under|below)\b"
    r"|\b(?:does not|doesn't|do not|don't|did not|didn't) (?:exceed|go over|go above|top|reach|hit|meet)\b")
NEG_OK_RE = re.compile(r"\b(never|not|hasn't|hadn't|haven't|has not|had not)\s+(been\s+)?(paid|sent money to|transferred to)\b"
                       r"|\bnot counting\b|\b(?:did not|didn't) fail\b|\b(?:were|was|did|are|is) not (?:successful|succeed(?:ed)?|succeeding)\b|\bno (more|less|fewer|greater|higher|lower) than\b|\bnot (more|less|fewer|greater|higher|lower) than\b")


SEG_SIG = r"\b(elderly|students?|salaried|business|expat[\s_-]famil(?:y|ies)|general)(?:'s)?\s+(?:customers?|accounts?|persons?|people|clients?)\b"
SIGNALS = [
    # (regex on the expanded leaf, builder) -- one clause that packs several plain conditions together
    (re.compile(r"\b(?:an?|the)\s+" + SEG_SIG), lambda m: {"fact": "event.customer.segment", "op": "eq",
                                                          "value": _enum_value("event.customer.segment", m.group(1))}),
    (re.compile(r"\b(?:sends?|makes?|pays?|it'?s|is)\s+(?:an?\s+)(mfs cash[\s-]?out|cash[\s-]?out|card payment|bill payment|transfer)\b"),
     lambda m: {"fact": "event.type", "op": "eq", "value": _enum_value("event.type", m.group(1))}),
    (re.compile(r"\bnever (?:paid|sent money to|transferred to)\b|\bnew payee\b|\bfirst time\b(?!.*\b(?:device|card|login|logged|merchant|seen|agent|biller|location|city|district)\b)"),
     lambda m: {"fact": "counterparty.is_new", "op": "eq", "value": True}),
    (re.compile(r"\b(?:by|over|via|through|using)\s+(npsb|beftn|rtgs|internal)\b"),
     lambda m: {"fact": "event.rail", "op": "eq", "value": m.group(1).upper()}),
    (re.compile(r"\b(online)\b"), lambda m: {"fact": "event.entry_mode", "op": "eq", "value": "ONLINE"}),
]


def _packed_clause(raw: str, ctx: Ctx, leaf: dict):
    """'an elderly customer sends a transfer of at least 30000 Taka to a payee they have never paid before':
    every plain condition packed into the clause is kept (all of them), never just the last one read."""
    full = _expand(raw, ctx)
    if _find_window(full)[0] is not None or re.search(r"\b(number of|how many|different|minutes?|latest|last|previous)\b", full):
        return leaf
    found = []
    for rx, build in SIGNALS:
        m = rx.search(full)
        if m:
            found.append((m.start(), build(m)))
    if not found:
        return leaf
    if leaf is None:
        # nothing read the clause as a whole: build it from its plain parts plus an amount comparison
        op, value, _rest = _operator(raw, ctx)
        kids = []
        if op in ("gt", "gte", "lt", "lte") and isinstance(value, int) and re.search(r"\btaka\b|\bamount\b", full):
            kids = [{"fact": "event.amount", "op": op, "value": value}]
        elif op is not None:
            raise CompileError(f"unparsed leaf: {raw}")
        if len(found) + len(kids) < 2:
            raise CompileError(f"unparsed leaf: {raw}")
        leaf = {"all": kids} if kids else None
    have = _leaf_facts(leaf, []) if leaf else []
    extra = [(pos, l) for pos, l in found if l["fact"] not in have]
    if not extra:
        return leaf
    kids = (leaf["all"] if "all" in leaf else [leaf]) if leaf else []
    parts = sorted(extra, key=lambda x: x[0])
    out = [l for _, l in parts if l["fact"] != "event.type"]
    tl = [l for _, l in parts if l["fact"] == "event.type"]
    facts = [l["fact"] for l in kids + out]
    if tl and not (facts and all(_exclusive_to(f, tl[0]["value"]) for f in facts)):
        out = tl + out
    if not out:
        return leaf
    allk = out + kids
    return allk[0] if len(allk) == 1 else {"all": allk}


ELLIPSIS_RE = re.compile(r"^\s*(?:it is |is |was |are |it's )?(?:the (?:number|integer) )?-?\d+"
                         r"(?:\s+(?:taka|tk|bdt|minutes?|days?|percent))?\s*(?:" + OL + "|" + OM + r")\s*$")


def compile_leaf(text: str, ctx: Ctx) -> dict:
    # "the hour is 1 or more and 5 or less": a bare bound reuses the subject of the comparison before it
    prev = getattr(ctx, "last_numeric", None)
    if prev and ELLIPSIS_RE.match(text):
        op, value, _ = _operator(text, ctx)
        if op in ("gte", "lte") and isinstance(value, int):
            return {"fact": prev, "op": op, "value": value}
    leaf = _compile_leaf_inner(text, ctx)
    if "fact" in leaf and leaf["op"] in ("gt", "gte", "lt", "lte") and not leaf["fact"].startswith("unknown:"):
        ctx.last_numeric = leaf["fact"]
    if "fact" in leaf and leaf["op"] == "not_missing":
        return {"not": {"fact": leaf["fact"], "op": "is_missing", "value": None}}
    if "fact" in leaf and leaf["op"] == "not_contains":
        return {"not": {"fact": leaf["fact"], "op": "contains_any", "value": leaf["value"]}}
    if "fact" in leaf and leaf["fact"] in BOOL_FACTS and leaf["op"] in ("eq", "neq") \
            and isinstance(leaf["value"], str) and leaf["value"] not in ctx.quotes:
        # a yes/no fact compared with a stray word ("the payee is new the customer is a student")
        raise CompileError(f"a yes/no fact compared with a word: {text.strip()}")
    return leaf


BOOL_FACTS = {"counterparty.is_new", "counterparty.confirmed_fraud", "txn.geo_is_home", "event.success"}


def _compile_leaf_inner(text: str, ctx: Ctx) -> dict:
    if getattr(ctx, "in_type", False):
        leaf = _compile_leaf(text, ctx)
    else:
        try:
            leaf = _compile_leaf(text, ctx)
        except CompileError:
            leaf = None
        leaf = _packed_clause(text.strip(), ctx, leaf)
        if leaf is None:
            raise CompileError(f"unparsed leaf: {text.strip()}")
    # a leaf that says "not" but came out as a plain positive equality lost its negation: never run it inverted
    raw = text.strip()
    if "fact" in leaf and leaf["op"] == "eq" and leaf["value"] is not False and NEG_RE.search(raw) \
            and not NEG_OK_RE.search(raw) and not leaf["fact"].startswith("unknown:"):
        raise CompileError(f"negation not understood: {raw}")
    if "fact" in leaf and leaf["op"] in ("gt", "gte", "lt", "lte") and not leaf["fact"].startswith("unknown:"):
        rest = NEG_CMP_RE.sub(" ", NEG_OK_RE.sub(" ", raw))
        if NEG_RE.search(rest):
            raise CompileError(f"negation not understood: {raw}")
    return leaf


def _compile_leaf(text: str, ctx: Ctx) -> dict:
    raw = text.strip()
    # "it's an MFS cash-out of more than 20000 Taka": the kind is part of the condition unless the rest
    # can only be true for that kind anyway ("it's a transfer to a payee they have never paid before").
    m = re.match(TYPE_SUBJ + r"\s*(?:'s|is|was)\s+(?:an?\s+)(?P<kind>" + KIND_ALT + r")\b\s*(?P<more>\S.*)$", raw)
    if m and not getattr(ctx, "in_type", False) and not re.match(r"(?:or|and|,)\b", m.group("more")):
        kinds = _kind_list(m.group("kind"))
        if kinds and len(kinds) == 1 and kinds[0] in ("TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"):
            ctx.in_type = True
            try:
                inner = compile_leaf(raw, ctx)
            finally:
                ctx.in_type = False
            facts = _leaf_facts(inner, [])
            if facts == ["event.type"]:
                # only the kind was read: the rest of the clause ("to the account "X-77"", "from a student")
                # would be dropped and the rule would fire on every event of that kind
                if re.search(r"\d|" + PH_OPEN + "|" + KW_OPEN + r"|[a-z]{3,}", m.group("more")) and not re.fullmatch(
                        r"\s*(?:payments?|transfers?|cash-?outs?|transactions?|txns?|events?)?\s*"
                        r"(?:tonight|now|again|today|this night|at all|of any (?:amount|size|kind)|of any amount at all)?\s*",
                        m.group("more")):
                    raise CompileError(f"part of the leaf was not read: {raw}")
                return inner
            if facts and all(_exclusive_to(f, kinds[0]) for f in facts if f != "event.type"):
                return inner
            tleaf = {"fact": "event.type", "op": "eq", "value": kinds[0]}
            return {"all": [tleaf] + (inner["all"] if "all" in inner else [inner])}
    m = re.fullmatch(TYPE_SUBJ + r"\s*(?:'s|is|was)\s+(?:not|something other than|anything other than|other than)\s+(?:(?:an?|the)\s+)?(" + KIND_ALT + r")", raw)
    if m:
        kinds = _kind_list(m.group(1))
        if kinds and len(kinds) == 1:
            return {"fact": "event.type", "op": "neq", "value": kinds[0]}
    m = re.fullmatch(TYPE_SUBJ + r"\s*(?:'s|is|was)?\s*(not\s+)?(?:(" + KW_OPEN + r"(?:in|notin)" + KW_CLOSE + r")\s*)?"
                     + PH_OPEN + r"p(\d+)" + PH_CLOSE, raw)
    if m:
        kinds = _kind_list(ctx.parens[int(m.group(3))])
        if kinds:
            neg = bool(m.group(1)) != (m.group(2) == KW_OPEN + "notin" + KW_CLOSE)
            return {"fact": "event.type", "op": "not_in" if neg else "in", "value": kinds}
    window, t = _find_window(raw)
    filt, t = _filters(t)
    ctx.filt = filt
    op, value, rest = _operator(t, ctx)
    full = _expand(t, ctx)

    looks_history = window is not None or re.search(
        r"\b(number of|how many|times|largest|biggest|highest|total|sum|different|distinct|latest|most recent|most recently|last|previous|prior)\b"
        r"|\bminutes? (since|ago)\b|\bminutes? (have|has) passed\b|\bswapped\b|\breset\b|\bchanged (their |the )?device\b|\bmoved\b",
        full) is not None

    fact = None
    if op is None and window is None:
        # boolean assertions and enum statements
        fact, value2 = _assertion(full, ctx)
        if fact:
            if fact in ("event.rail", "event.customer.segment", "event.entry_mode", "event.type",
                        "event.customer.age_band") and re.search(r"\b(not|isn't|wasn't|aren't|never)\b", full):
                return {"fact": fact, "op": "neq", "value": value2}
            return {"fact": fact, "op": "eq", "value": value2}

    if looks_history:
        f = _feature(t, ctx, window)
        if f not in ("UNKNOWN", "AMBIG", None):
            fact = f
        elif window is not None or re.search(r"\bnumber of\b|\bhow many\b|\bdifferent\b|\bdistinct\b", full):
            if window is None and re.search(r"\bbeneficiary\b", full) and re.search(r"\bminutes?\b", full):
                ef = _event_field(rest, _expand(t, ctx), op, value)  # "the number of minutes since ... added as a beneficiary"
            else:
                ef = None if (window is not None or re.search(r"\bminutes?\b", full)) else _event_field(rest, _expand(t, ctx), op, value)
            fact = ef or ("unknown:" + re.sub(r"\s+", "_", raw)[:60])
    if fact is None:
        fact = _event_field(rest, _expand(t, ctx), op, value)
        if fact in ("event.memo", "event.method", "event.device_id") and re.search(
                r"\b(previous|prior|latest|last|most recent|most recently|earlier|changed to|moved to|switched to)\b", full):
            fact = "unknown:" + re.sub(r"\s+", "_", raw)[:60]
    if fact is None and looks_history:
        f = _feature(t, ctx, window)
        if f not in ("UNKNOWN", "AMBIG", None):
            fact = f
    if fact is None:
        if op is None:
            raise CompileError(f"unparsed leaf: {raw}")
        fact = "unknown:" + re.sub(r"\s+", "_", raw)[:60]
    if op is None:
        # bare boolean statement about a boolean fact
        if fact in ("counterparty.is_new", "counterparty.confirmed_fraud", "txn.geo_is_home"):
            if fact == "counterparty.is_new":
                neg = re.search(r"\b(is|was)\s+not\s+(a\s+)?new\b|\b(isn't|wasn't)\s+(a\s+)?new\b|\bnot a new payee\b"
                                r"|\b(already|previously|has|had) (been )?paid\b(?!.*\bnever\b)", full)
            elif fact == "txn.geo_is_home":
                neg = re.search(r"\b(not|never|isn't|wasn't|outside|away from|other than|elsewhere)\b", full)
            else:
                neg = re.search(r"\b(not|never|isn't|wasn't)\b", full)
            return {"fact": fact, "op": "eq", "value": not neg}
        raise CompileError(f"no operator: {raw}")
    value = _fix_value(fact, value)
    marks = (PH_OPEN, PH_CLOSE, KW_OPEN, KW_CLOSE)
    if any(isinstance(x, str) and any(c in x for c in marks)
           for x in (value if isinstance(value, list) else [value])):
        raise CompileError(f"placeholder leaked into value: {raw}")
    if fact == "event.customer.age_band" and isinstance(value, int):
        # "aged 60 or more" is the enum "60+", not a number
        if value == 60 and op == "gte":
            if re.search(r"\b(not|isn't|wasn't|aren't|never)\b", raw):
                return {"fact": fact, "op": "neq", "value": "60+"}
            return {"fact": fact, "op": "eq", "value": "60+"}
        if value == 60 and op == "lt" and not re.search(r"\b(not|isn't|wasn't|aren't|never)\b", raw):
            return {"fact": fact, "op": "neq", "value": "60+"}
    if op in ("gt", "gte", "lt", "lte") and isinstance(value, int) and fact in NON_NUMERIC_FACTS:
        return _compound_amount(rest, op, value, ctx, raw)
    return {"fact": fact, "op": op, "value": value}


NON_NUMERIC_FACTS = {"counterparty.is_new", "counterparty.confirmed_fraud", "txn.geo_is_home", "event.entry_mode",
                     "event.rail", "event.customer.segment", "event.type", "event.merchant.country",
                     "event.merchant.category", "event.biller_category", "event.memo", "event.geo"}


def _compound_amount(rest: str, op, value, ctx: Ctx, raw: str):
    """'a card payment made online for at least 5000 Taka' -> all[entry mode ONLINE, amount >= 5000]."""
    mark = KW_OPEN + "val" + KW_CLOSE
    i = rest.find(mark)
    if i < 0:
        raise CompileError(f"numeric comparison on a non-numeric fact: {raw}")
    before = rest[:i]
    after = rest[i + len(mark):]
    before = re.sub(r"\b(of|for|worth|amounting to|with an amount of|with amount)\s*$", " ", before.strip())
    after = re.sub(r"^\s*(taka|tk|bdt)\b", " ", after)
    sub = (before + " " + after).strip(" ,")
    sub = re.sub(r"\s+", " ", sub)
    leaf = compile_leaf(sub, ctx)
    if leaf.get("fact") in (None, "event.amount") or str(leaf.get("fact", "")).startswith("unknown:"):
        raise CompileError(f"numeric comparison on a non-numeric fact: {raw}")
    amt = {"fact": "event.amount", "op": op, "value": value}
    head = re.sub(r"^" + TYPE_SUBJ + r"\s*(?:'s|is|was)?\s*(?:(?:an?|the)\s+)?(?:" + KIND_ALT + r")?", "", before.strip()).strip(" ,")
    return {"all": [leaf, amt] if head else [amt, leaf]}


def _assertion(full: str, ctx: Ctx):
    s = full
    if re.search(r"^(?:the |this |that )?(?:login|log-in|sign-in|login attempt)\s+(?:failed|was unsuccessful|was not successful|"
                 r"did not succeed|didn't succeed|was a failure)$", s.strip()):
        return "event.success", False
    if re.search(r"^(?:the |this |that )?(?:login|log-in|sign-in|login attempt)\s+(?:succeeded|was successful|did not fail|"
                 r"didn't fail|worked)$", s.strip()):
        return "event.success", True
    m = re.search(r"\baged\s+(18\s*(?:-|to)\s*25|26\s*(?:-|to)\s*35|36\s*(?:-|to)\s*45|46\s*(?:-|to)\s*59|60\s*(?:\+|" + OM + r"|or older|or over|and over|and older|plus))", s)
    if m:
        return "event.customer.age_band", _enum_value("event.customer.age_band", m.group(1).strip())
    if re.search(r"\bconfirmed\b.*\bfraud", s):
        neg = re.search(r"\b(not|never|isn't|wasn't|hasn't|haven't)\b", s)
        return "counterparty.confirmed_fraud", not neg
    if re.search(r"\b(has|have|had|already|previously)\s+(already\s+|previously\s+)?(paid|sent money to|transferred to)\b.*\bbefore\b", s) \
            and not re.search(r"\b(never|not|hasn't|hadn't)\b", s):
        return "counterparty.is_new", False
    if re.search(r"\bnever (paid|sent|transferred)\b|\bnew payee\b|\bhas not paid\b|\bhasn't paid\b|\bnot paid .* before\b|\bfor the first time\b", s):
        return "counterparty.is_new", True
    if re.search(r"\b(made|happening|happens|done|sent|initiated|is|was)\b.*\b(from|in|at)\b.*\b(home|usual)\b", s):
        neg = re.search(r"\b(not|isn't|wasn't|never|outside|away from|other than)\b", s)
        return "txn.geo_is_home", not neg
    for field, fact in (("rail", "event.rail"), ("segment", "event.customer.segment"), ("entry_mode", "event.entry_mode")):
        for pat, v in ENUMS[field]:
            if field == "rail":
                if re.search(r"\b(sent|made|going|goes|paid|transferred)?\s*(by|over|via|through|on|using)\s+(the\s+)?" + pat + r"\b", s) or \
                        re.search(r"\bis an? " + pat + r" transfer\b|\b" + pat + r" transfer\b|\bthe rail is " + pat + r"\b", s):
                    return fact, v
            elif field == "segment":
                if re.search(r"\b(customer|they|the customer)\b.*\b(is|are|belongs? to|is in|is part of|comes? from|is from)\s+(not\s+)?(an?\s+|the\s+)?" + pat + r"\b|\b" + pat + r" customers?\b", s):
                    return fact, v
            else:
                if re.search(r"\b(made|used|paid|done|happens|is|was)\b.*\b" + pat + r"\b|\b" + pat + r" (payment|purchase|transaction)\b", s):
                    return fact, v
    m = re.search(r"\b(?:it'?s|it is|this is|the event is|the payment is|is) (?:an? )?(mfs cash[\s-]?out|cash[\s-]?out|card payment|bill payment|transfer)\b", s)
    if m:
        return "event.type", _enum_value("event.type", m.group(1))
    return None, None


# ======================================================================= rule / ruleset

def normalise(text: str) -> str:
    t = text.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    t = t.replace(" ", " ")
    return re.sub(r"\s+", " ", t).strip()


def _norm_numbers(t: str) -> str:
    """Amounts as people write them (outside quotes): 50,000 / 1,00,000 / Tk 500 / BDT 500 / 50k / 1.5 lakh / 2 crore."""
    def _grp(m):
        return m.group(0).replace(",", "")
    # 1,000 / 50,000 / 1,000,000 and the Indian 1,00,000 / 10,00,000 (no space after the commas)
    t = re.sub(r"(?<![\d,.])(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?!\d|,\d)", _grp, t)
    # currency before the number
    t = re.sub(r"(?i)(?:\btk\.?|\bbdt|৳)\s*(\d+)", r"\1 taka", t)
    t = re.sub(r"(\d+)\s*৳", r"\1 taka", t)

    def _mult(m):
        n = float(m.group(1)) * {"k": 1000, "thousand": 1000, "lakh": 100000, "lac": 100000, "lakhs": 100000,
                                 "crore": 10000000, "crores": 10000000}[m.group(2).lower()]
        if n != int(n):
            return m.group(0)
        return str(int(n))
    t = re.sub(r"(?i)\b(\d+(?:\.\d+)?)\s*(k|thousand|lakhs?|lac|crores?)\b", _mult, t)
    # 50000.00 -> 50000
    t = re.sub(r"\b(\d+)\.0+\b", r"\1", t)
    # multiples of the monthly average are percentages of it: "3 times / twice / triple the average" -> N00 percent of
    avg = r"(?=(?:the|their|its|this|his|her)\s+(?:customer'?s?\s+|account'?s?\s+)?(?:[\w-]+\s+){0,3}(?:average|avg|mean)\b)"
    t = re.sub(r"(?i)\b(\d+)\s*(?:times|x)\s+(?:as much as\s+|of\s+)?" + avg, lambda m: f"{int(m.group(1)) * 100} percent of ", t)
    t = re.sub(r"(?i)\b(\d+)\s*times\s+(or (?:more|less|greater|fewer))\s+(?:as much as\s+|of\s+)?" + avg,
               lambda m: f"{int(m.group(1)) * 100} percent {m.group(2)} of ", t)
    t = re.sub(r"(?i)\b(?:twice|double)\s+(?:as much as\s+)?" + avg, "200 percent of ", t)
    t = re.sub(r"(?i)\b(?:triple|thrice|three times)\s+(?:as much as\s+)?" + avg, "300 percent of ", t)
    t = re.sub(r"(?i)\b(exceeds|is more than|is above|is over|is greater than|is higher than)\s+" + avg,
               "is more than 100 percent of ", t)
    # durations: 60 mins / 60min / 1 hour / 2 hrs / the last hour / half an hour -> minutes
    t = re.sub(r"(?i)\b(\d+)\s*(?:mins?\.?|minute)(?=\W|$)", r"\1 minutes", t)
    t = re.sub(r"(?i)\b(\d+)\s*(?:hours?|hrs?)\b", lambda m: f"{int(m.group(1)) * 60} minutes", t)
    t = re.sub(r"(?i)\b(?:half an hour|half-an-hour|half hour|half-hour)\b", "30 minutes", t)
    t = re.sub(r"(?i)\b(?:in |within )?(?:an|one) hour\b(?!\s+(?:of|is|was|shows?|reads?)\b)",
               lambda m: ("in the 60 minutes" if m.group(0).lower().startswith(("in ", "within ")) else "60 minutes"), t)
    t = re.sub(r"(?i)\b(the )(?:last|past|previous) hour\b", r"\1past 60 minutes", t)
    t = re.sub(r"(?i)\bthe hour before\b", "the 60 minutes before", t)
    t = re.sub(r"(?i)\bwithin (?:the )?(\d+ minutes before)\b", r"in the \1", t)
    t = re.sub(r"(?i)\bwithin the (last|past) (\d+ minutes)\b", r"in the \1 \2", t)
    return t


MONEY_KINDS = r"(?:mfs cash[\s-]?outs?|cash[\s-]?outs?|card payments?|bill payments?|transfers?)"
KIND_INTRO_RE = re.compile(
    r"(?:^|(?<=[.;:,]\s)|(?<=\s))(?:look(?:ing)?\s+(?:out\s+)?for|watch\s+(?:out\s+)?for|catch|check|for|on)\s+"
    r"(?:any|every|each|all|an?)\s+(?P<k>" + MONEY_KINDS + r"(?:\s*(?:,\s*)?(?:or|and)\s+(?:an?\s+)?" + MONEY_KINDS + r")*)"
    r"\s+(?P<w>where|in which|that|whose|when|if)\b")
KIND_INTRO2_RE = re.compile(
    r"^(?:look(?:ing)?\s+(?:out\s+)?for|watch\s+(?:out\s+)?for|catch)\s+(?P<k>" + MONEY_KINDS
    + r"(?:\s*(?:,\s*)?(?:or|and)\s+" + MONEY_KINDS + r")*)\s+(?P<w>where|in which|that|whose|when|if)\b")


# "For MFS cash-outs, if ...", "On card payments, when ...": only at the start of a sentence.
KIND_INTRO3_RE = re.compile(
    r"(?:^|(?<=[.;:]\s))(?:for|on|with)\s+(?P<k>" + MONEY_KINDS
    + r"(?:\s*(?:,\s*)?(?:or|and)\s+" + MONEY_KINDS + r")*)\s*,?\s+(?:(?:this|it|the rule) applies\s+(?:only\s+)?)?"
    r"(?P<w>where|in which|that|whose|when|if)\b")


def _kind_intro(low: str):
    """'For any transfer where ...' / 'Look for MFS cash-outs where ...': the kind is part of the condition."""
    m = KIND_INTRO_RE.search(low) or KIND_INTRO2_RE.search(low) or KIND_INTRO3_RE.search(low)
    if not m:
        return low, None
    kinds = _kind_list(m.group("k"))
    if not kinds:
        return low, None
    repl = "if the " if m.group("w") == "whose" else "if "
    return low[:m.start()] + repl + low[m.end():], kinds


def _with_kinds(when: dict, kinds: list) -> dict:
    facts = [f for f in _leaf_facts(when, []) if f != "event.type"]
    if len(kinds) == 1 and facts and all(_exclusive_to(f, kinds[0]) for f in facts):
        return when
    tleaf = ({"fact": "event.type", "op": "eq", "value": kinds[0]} if len(kinds) == 1
             else {"fact": "event.type", "op": "in", "value": kinds})
    if "all" in when:
        return {"all": [tleaf] + when["all"]}
    return {"all": [tleaf, when]}


UNLESS_RE = re.compile(r"\b(?:unless|except (?:when|if|where|in case)|except for when|excluding when|other than when|"
                       r"but not (?:if|when|where))\b")
OR_SAFE_RE = re.compile(r"\bor (?:less|fewer|lower|earlier|smaller|below|under|more|greater|higher|larger|longer|older|above|"
                        r"bigger|over|later)\b|\bmissing or null\b|\bnull or missing\b")


def _rewrite_connectives(low: str) -> str:
    """'unless X' / 'except when X' -> not X; 'neither A nor B' -> not (A or B); 'A but B' -> A and B;
    'not all of these' -> it is not the case that all of these."""
    low = re.sub(r"\band\s*/\s*or\b", "or", low)
    art = r"(?=(?:the|it|it's|this|their|its|an?|they|he|she|there|both|either|all|any)\b)"
    low = re.sub(r"\s+(?:&|\+|--|plus|while|whilst|along with|together with|as well as)\s+" + art, " and ", low)
    if re.search(r"\s/\s+" + art, low):
        raise CompileError("'/' between two conditions is ambiguous")
    low = re.sub(r"\bone or more of (?:these|the following)(?: conditions)?(?: (?:holds?|is true|are true|applies|apply|is met|are met))?\s*:",
                 "any one of these is true:", low)
    low = re.sub(r"\bneither\b", "it is not the case that either", low)
    low = re.sub(r"\bnor\b", "or", low)
    low = re.sub(r"(?<![a-z])(?<!is )not (?=(?:all of these|any one of these|any of these|both)\b)",
                 "it is not the case that ", low)
    low = re.sub(r",?\s+but\s+(?!not (?:if|when|where)\b)", " and ", low)
    while True:
        m = UNLESS_RE.search(low)
        if not m:
            break
        tail = low[m.end():]
        end = re.search(r"[,.;:]", tail)
        clause = tail[:end.start()] if end else tail
        if re.search(r"\b(and|or|both|either|all of|any one of|any of)\b", OR_SAFE_RE.sub(" ", clause)):
            raise CompileError("an 'unless' clause with several conditions is ambiguous")
        before = low[:m.start()]
        cond_before = any(mm.start() < m.start() for mm in INTRO_RE.finditer(low)) or \
            (before.strip(" ,") != "" and not re.search(r"\b(approve|hold|decline)\b", before))
        if cond_before:
            low = before.rstrip(" ,") + " and it is not the case that" + tail
        else:
            low = before + "if it is not the case that" + tail
    return low


def compile_rule_text(text: str) -> dict:
    ctx = Ctx()
    t = normalise(text)

    def _q(m):
        ctx.quotes.append(m.group(1))
        return f"{PH_OPEN}q{len(ctx.quotes) - 1}{PH_CLOSE}"
    t = re.sub(r'"([^"]*)"', _q, t)
    t = _norm_numbers(t)
    low = t.lower()
    low = _rewrite_connectives(low)
    low, intro_kinds = _kind_intro(low)
    decision, reason, freeze, stop, dmatch, rspan = extract_outcome(low)
    cond_text = condition_span(low, dmatch, rspan)
    prot = protect(cond_text, ctx)
    tokens = tokenize(prot)
    p = Parser(tokens, ctx)
    when = p.parse_list()
    if p.peek() is not None:
        raise CompileError("trailing tokens")
    if intro_kinds:
        when = _with_kinds(when, intro_kinds)
    return {"when": when, "then": {"decision": decision, "reason": reason, "freeze": freeze},
            "stop": stop}


_CACHE: dict[str, dict] = {}


def has_unknown(cond) -> bool:
    if "all" in cond or "any" in cond:
        return any(has_unknown(c) for c in cond.get("all", cond.get("any", [])))
    if "not" in cond:
        return has_unknown(cond["not"])
    return cond["fact"].startswith("unknown:")


def outcome_only(text: str):
    t = normalise(text)
    t = re.sub(r'"([^"]*)"', " Q ", t)
    decision, reason, freeze, stop, _, _ = extract_outcome(t.lower())
    return {"decision": decision, "reason": reason, "freeze": freeze}, stop


async def compile_one(text: str) -> dict:
    if text in _CACHE:
        return _CACHE[text]
    det = None
    err = None
    try:
        det = compile_rule_text(text)
    except Exception as exc:  # noqa
        err = exc
    from . import llm
    if llm.enabled() and (det is None or has_unknown(det["when"])):
        try:
            res = await llm.compile_rule(text)
            if res is not None:
                then, stop = (det["then"], det["stop"]) if det is not None else outcome_only(text)
                det = {"when": res["when"], "then": then, "stop": stop}
        except Exception as exc:  # noqa
            print(f"[compile] llm failed: {exc!r}", flush=True)
    if det is None:
        raise CompileError(str(err))
    _CACHE[text] = det
    return det


async def compile_ruleset(rs: dict):
    """Returns (LiveRules, ok)."""
    from .engine import LiveRules
    rules = []
    try:
        enabled = [r for r in rs["rules"] if r["enabled"]]
        results = await asyncio.gather(*(compile_one(r["text"]) for r in enabled),
                                       return_exceptions=True)
        for r, res in zip(enabled, results):
            if isinstance(res, Exception):
                # One unreadable rule must not sink the whole ruleset: it never matches.
                print(f"[compile] rule {r['id']} failed: {res}", flush=True)
                continue
            rules.append({"id": r["id"], "priority": r["priority"], "enabled": True, **res})
    except Exception as exc:  # noqa
        print(f"[compile] ruleset failed: {exc}", flush=True)
        return None, False
    return LiveRules(rs["default"], rules, rs.get("version", "")), True
