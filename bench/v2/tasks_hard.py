"""Lift v2, round 2: six harder tasks, added after the pilot showed Claude Haiku solving all 14
round-1 tasks (results/lift_v2_pilot.jsonl). Symptom-only issues, several root causes,
or large specs. Same format as tasks.py; imported there.
"""
from tasks import task  # noqa: F401  (registers into tasks.TASKS)

# ---------------------------------------------------------------- 15 cron next fire time
task("cron_next", """
Our scheduler fires at the wrong times. Three reports from users:

1. `0 9 1 * MON` should run at 09:00 on the 1st of every month *and* every Monday (that is how
   cron treats a restricted day-of-month together with a restricted day-of-week), but it only
   runs when the 1st is a Monday.
2. `0 0 29 2 *` raises `ValueError: no fire time` instead of returning the next Feb 29.
3. `*/20 1-10/3 * * 7` never fires on Sundays (7 and 0 both mean Sunday), and the hour list
   comes out wrong.

`next_fire(expr, after)` in `cronlite/` returns the first minute strictly after `after` that
matches. Fields: minute hour day-of-month month day-of-week; each field supports `*`, numbers,
lists `a,b`, ranges `a-b`, steps `*/n` and `a-b/n`, and month/day names (JAN..DEC, SUN..SAT,
any case).
""", {
    "cronlite/__init__.py": "from .schedule import next_fire\n",
    "cronlite/fields.py": '''
MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
DAYS = {d: i for i, d in enumerate("sun mon tue wed thu fri sat".split())}
BOUNDS = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 6)]


def _num(tok, names):
    tok = tok.lower()
    return names[tok] if tok in names else int(tok)


def parse_field(text, index):
    lo, hi = BOUNDS[index]
    names = MONTHS if index == 3 else DAYS if index == 4 else {}
    out = set()
    for part in text.split(","):
        step = 1
        if "/" in part:
            part, s = part.split("/")
            step = int(s)
            part = "*"
        if part == "*":
            a, b = lo, hi
        elif "-" in part:
            x, y = part.split("-")
            a, b = _num(x, names), _num(y, names)
        else:
            a = b = _num(part, names)
        out.update(range(a, b + 1, step))
    return out
''',
    "cronlite/schedule.py": '''
from datetime import timedelta

from .fields import parse_field


def parse(expr):
    parts = expr.split()
    if len(parts) != 5:
        raise ValueError("need 5 fields")
    return [parse_field(p, i) for i, p in enumerate(parts)]


def matches(fields, t):
    minute, hour, dom, month, dow = fields
    return (t.minute in minute and t.hour in hour and t.month in month
            and t.day in dom and (t.isoweekday() % 7) in dow)


def next_fire(expr, after):
    fields = parse(expr)
    t = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    for _ in range(366 * 24 * 60):
        if matches(fields, t):
            return t
        t += timedelta(minutes=1)
    raise ValueError("no fire time")
''',
    "tests/test_basic.py": '''
from datetime import datetime

from cronlite import next_fire


def test_every_15():
    assert next_fire("*/15 * * * *", datetime(2025, 1, 1, 10, 7)) == datetime(2025, 1, 1, 10, 15)


def test_daily():
    assert next_fire("30 6 * * *", datetime(2025, 3, 1, 7, 0)) == datetime(2025, 3, 2, 6, 30)
''',
}, '''
from datetime import datetime

import pytest

from cronlite import next_fire


def test_dom_or_dow():
    # 2025-09-01 is a Monday; 2025-10-01 is a Wednesday
    assert next_fire("0 9 1 * MON", datetime(2025, 9, 1, 9, 0)) == datetime(2025, 9, 8, 9, 0)
    assert next_fire("0 9 1 * MON", datetime(2025, 9, 29, 9, 0)) == datetime(2025, 10, 1, 9, 0)
    assert next_fire("0 9 * * MON", datetime(2025, 9, 29, 9, 0)) == datetime(2025, 10, 6, 9, 0)
    assert next_fire("0 9 13 * *", datetime(2025, 9, 29, 9, 0)) == datetime(2025, 10, 13, 9, 0)


def test_leap_day():
    assert next_fire("0 0 29 2 *", datetime(2025, 3, 1)) == datetime(2028, 2, 29, 0, 0)


def test_sunday_seven_and_range_steps():
    # 2025-09-07 is a Sunday
    assert next_fire("*/20 1-10/3 * * 7", datetime(2025, 9, 6, 23, 0)) == datetime(2025, 9, 7, 1, 0)
    assert next_fire("*/20 1-10/3 * * 7", datetime(2025, 9, 7, 1, 40)) == datetime(2025, 9, 7, 4, 0)
    assert next_fire("0 0 * * 0", datetime(2025, 9, 7, 0, 0)) == datetime(2025, 9, 14, 0, 0)


def test_names_any_case_and_month_ranges():
    assert next_fire("0 12 * jun-aug sat", datetime(2025, 9, 1)) == datetime(2026, 6, 6, 12, 0)
    assert next_fire("5,10 0 1 Jan,JUL *", datetime(2025, 1, 1, 0, 5)) == datetime(2025, 1, 1, 0, 10)


def test_bad_field_count():
    with pytest.raises(ValueError):
        next_fire("* * * *", datetime(2025, 1, 1))
''', {
    "cronlite/fields.py": '''
MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
DAYS = {d: i for i, d in enumerate("sun mon tue wed thu fri sat".split())}
BOUNDS = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 7)]


def _num(tok, names):
    tok = tok.lower()
    return names[tok] if tok in names else int(tok)


def parse_field(text, index):
    lo, hi = BOUNDS[index]
    names = MONTHS if index == 3 else DAYS if index == 4 else {}
    out = set()
    for part in text.split(","):
        step = 1
        if "/" in part:
            part, s = part.split("/")
            step = int(s)
        if part == "*":
            a, b = lo, hi
        elif "-" in part:
            x, y = part.split("-")
            a, b = _num(x, names), _num(y, names)
        else:
            a = b = _num(part, names)
        out.update(range(a, b + 1, step))
    if index == 4 and 7 in out:
        out.discard(7)
        out.add(0)
    return out
''',
    "cronlite/schedule.py": '''
import calendar
from datetime import datetime, timedelta

from .fields import parse_field


def parse(expr):
    parts = expr.split()
    if len(parts) != 5:
        raise ValueError("need 5 fields")
    fields = [parse_field(p, i) for i, p in enumerate(parts)]
    return fields, parts[2] != "*", parts[4] != "*"


def _day_ok(fields, dom_r, dow_r, d):
    dom, dow = fields[2], fields[4]
    in_dom, in_dow = d.day in dom, (d.isoweekday() % 7) in dow
    if dom_r and dow_r:
        return in_dom or in_dow
    return in_dom and in_dow


def next_fire(expr, after):
    fields, dom_r, dow_r = parse(expr)
    minute, hour, _, month, _ = fields
    t = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    day = datetime(t.year, t.month, t.day)
    for _ in range(366 * 9):
        if day.month in month and _day_ok(fields, dom_r, dow_r, day):
            for h in sorted(hour):
                for m in sorted(minute):
                    cand = day.replace(hour=h, minute=m)
                    if cand >= t:
                        return cand
        day += timedelta(days=1)
    raise ValueError("no fire time")
''',
})


# ---------------------------------------------------------------- 16 ledger snapshot replay
task("ledger_replay", """
Account balances are wrong after a restart. We rebuild balances from the latest snapshot plus
the events after it, and for some accounts the rebuilt balance differs from replaying the whole
event log from scratch. Monthly statements are also sometimes off by a cent. Rebuilding from any
snapshot must give exactly the same balances as a full replay. Amounts can carry fractions of a
cent (fees); statement totals and balances must be computed exactly and rounded half up to the cent.
""", {
    "ledger/__init__.py": "",
    "ledger/events.py": '''
from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    ts: int            # seconds since epoch; several events can share a timestamp
    seq: int           # position in the log, unique and increasing
    account: str
    amount: str        # decimal string, e.g. "10.10"; negative = debit
''',
    "ledger/store.py": '''
def apply(balances, event):
    balances[event.account] = balances.get(event.account, 0.0) + float(event.amount)
    return balances


def replay(events, balances=None):
    balances = dict(balances or {})
    for e in sorted(events, key=lambda e: e.seq):
        apply(balances, e)
    return balances
''',
    "ledger/snapshot.py": '''
from .store import replay


def take(events, at_ts):
    """Balances including every event with ts <= at_ts."""
    return {"ts": at_ts, "balances": replay([e for e in events if e.ts <= at_ts])}


def rebuild(snapshot, events):
    later = [e for e in events if e.ts >= snapshot["ts"]]
    return replay(later, snapshot["balances"])
''',
    "ledger/statement.py": '''
from .store import replay


def monthly_total(events, account, start_ts, end_ts):
    """Net change for an account over [start_ts, end_ts), as a string with 2 decimals."""
    total = 0.0
    for e in events:
        if e.account == account and start_ts <= e.ts < end_ts:
            total += float(e.amount)
    return f"{total:.2f}"


def balance(events, account):
    return f"{replay(events).get(account, 0.0):.2f}"
''',
    "tests/test_basic.py": '''
from ledger.events import Event
from ledger.snapshot import rebuild, take
from ledger.store import replay


def test_replay_simple():
    ev = [Event(1, 1, "a", "5.00"), Event(2, 2, "a", "-2.50")]
    assert replay(ev) == {"a": 2.5}


def test_snapshot_between_timestamps():
    ev = [Event(1, 1, "a", "5.00"), Event(3, 2, "a", "1.00")]
    snap = take(ev, 2)
    assert rebuild(snap, ev)["a"] == replay(ev)["a"]
''',
}, '''
import random
from decimal import Decimal

from ledger.events import Event
from ledger.snapshot import rebuild, take
from ledger.statement import balance, monthly_total
from ledger.store import replay


def log():
    rng = random.Random(4)
    ev, seq = [], 0
    for ts in range(1, 60):
        for _ in range(rng.randint(1, 3)):
            seq += 1
            ev.append(Event(ts, seq, rng.choice("abc"), f"{rng.randint(-999, 999) / 100:.2f}"))
    return ev


def as_dec(b):
    return {k: Decimal(str(v)).quantize(Decimal("0.01")) for k, v in b.items()}


def test_rebuild_equals_full_replay_at_every_timestamp():
    ev = log()
    full = as_dec(replay(ev))
    for ts in range(0, 61):
        assert as_dec(rebuild(take(ev, ts), ev)) == full, ts


def test_statement_exact():
    ev = [Event(1, i, "a", "0.10") for i in range(1, 4)] + [Event(5, 9, "a", "-0.30")]
    assert monthly_total(ev, "a", 0, 2) == "0.30"
    assert balance(ev, "a") == "0.00"
    ev2 = [Event(1, 1, "b", "1.005"), Event(1, 2, "b", "1.000")]
    assert monthly_total(ev2, "b", 0, 9) == "2.01"
    ev3 = [Event(1, 1, "c", "0.125")]
    assert monthly_total(ev3, "c", 0, 9) == "0.13" and balance(ev3, "c") == "0.13"


def test_replay_exact_decimal():
    ev = [Event(1, i, "a", "0.10") for i in range(1, 11)]
    assert as_dec(replay(ev)) == {"a": Decimal("1.00")}
    assert balance(ev, "a") == "1.00"
''', {
    "ledger/store.py": '''
from decimal import Decimal


def apply(balances, event):
    balances[event.account] = Decimal(str(balances.get(event.account, 0))) + Decimal(event.amount)
    return balances


def replay(events, balances=None):
    balances = {k: Decimal(str(v)) for k, v in (balances or {}).items()}
    for e in sorted(events, key=lambda e: e.seq):
        apply(balances, e)
    return balances
''',
    "ledger/snapshot.py": '''
from .store import replay


def take(events, at_ts):
    """Balances including every event with ts <= at_ts."""
    return {"ts": at_ts, "balances": replay([e for e in events if e.ts <= at_ts])}


def rebuild(snapshot, events):
    later = [e for e in events if e.ts > snapshot["ts"]]
    return replay(later, snapshot["balances"])
''',
    "ledger/statement.py": '''
from decimal import ROUND_HALF_UP, Decimal

from .store import replay


def _fmt(x):
    return str(Decimal(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def monthly_total(events, account, start_ts, end_ts):
    """Net change for an account over [start_ts, end_ts), as a string with 2 decimals."""
    total = Decimal(0)
    for e in events:
        if e.account == account and start_ts <= e.ts < end_ts:
            total += Decimal(e.amount)
    return _fmt(total)


def balance(events, account):
    return _fmt(replay(events).get(account, Decimal(0)))
''',
})


# ---------------------------------------------------------------- 17 unicode table widths
task("table_width", """
`render(rows)` in `tabletext/render.py` misaligns columns when cells contain Japanese or Chinese
characters, emoji, or accented names written with combining marks (e.g. "Jose" + U+0301). Columns
must line up on a terminal: East Asian wide and fullwidth characters take two cells, combining
marks and zero-width characters (U+200B, U+200D, U+FE0F) take none, everything else one.
Cells are padded with spaces on the right; columns are separated by " | "; there is no trailing
whitespace on any line. A header separator line uses "-" for each cell width and "-+-" between columns.
""", {
    "tabletext/__init__.py": "",
    "tabletext/width.py": '''
def cell_width(text):
    return len(text)
''',
    "tabletext/render.py": '''
from .width import cell_width


def render(rows):
    widths = [max(cell_width(r[i]) for r in rows) for i in range(len(rows[0]))]
    lines = []
    for n, row in enumerate(rows):
        lines.append(" | ".join(c.ljust(w) for c, w in zip(row, widths)))
        if n == 0:
            lines.append("-+-".join("-" * w for w in widths))
    return "\\n".join(lines)
''',
    "tests/test_basic.py": '''
from tabletext.render import render


def test_ascii():
    assert render([["a", "bb"], ["ccc", "dd"]]) == "a   | bb\\n----+---\\nccc | dd"
''',
}, '''
from tabletext.render import render
from tabletext.width import cell_width


def test_widths():
    assert cell_width("日本") == 4
    assert cell_width("José") == 4
    assert cell_width("Jose\\u0301") == 4
    assert cell_width("ＡＢ") == 4
    assert cell_width("a\\u200bb") == 2
    assert cell_width("") == 0


def test_cjk_alignment_and_no_trailing_space():
    out = render([["name", "city"], ["田中", "東京"], ["Ann", "Oslo"]])
    assert out == "name | city\\n-----+-----\\n田中 | 東京\\nAnn  | Oslo"
    assert all(line == line.rstrip() for line in out.split("\\n"))


def test_combining_alignment():
    out = render([["n", "x"], ["Jose\\u0301", "1"], ["Bob", "22"]])
    assert out == "n    | x\\n-----+---\\nJose\\u0301 | 1\\nBob  | 22"
''', {
    "tabletext/width.py": '''
import unicodedata

_ZERO = {"\\u200b", "\\u200c", "\\u200d", "\\ufe0f", "\\ufe0e"}


def cell_width(text):
    w = 0
    for ch in text:
        if ch in _ZERO or unicodedata.combining(ch) or unicodedata.category(ch) in ("Mn", "Me", "Cf"):
            continue
        w += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return w
''',
    "tabletext/render.py": '''
from .width import cell_width


def _pad(text, width):
    return text + " " * (width - cell_width(text))


def render(rows):
    widths = [max(cell_width(r[i]) for r in rows) for i in range(len(rows[0]))]
    lines = []
    for n, row in enumerate(rows):
        lines.append(" | ".join(_pad(c, w) for c, w in zip(row, widths)).rstrip())
        if n == 0:
            lines.append("-+-".join("-" * w for w in widths))
    return "\\n".join(lines)
''',
})


# ---------------------------------------------------------------- 18 DAG cache invalidation
task("stale_totals", """
After updating an item's price, the cart total and the invoice total still show the old value
until the process restarts. Some other derived values update, some don't. Every value computed
from a changed input, directly or through other computed values, must be recomputed on its next
read; values that do not depend on the change must not be recomputed (they are expensive).
""", {
    "calc/__init__.py": "",
    "calc/graph.py": '''
class Graph:
    """Inputs and cached computed values. compute(name, fn, deps): fn(*dep_values)."""

    def __init__(self):
        self.inputs, self.rules, self.cache, self.users = {}, {}, {}, {}
        self.calls = {}

    def set_input(self, name, value):
        self.inputs[name] = value
        self._invalidate(name)

    def compute(self, name, fn, deps):
        self.rules[name] = (fn, deps)
        for d in deps:
            self.users.setdefault(d, set()).add(name)

    def get(self, name):
        if name in self.inputs:
            return self.inputs[name]
        if name not in self.cache:
            fn, deps = self.rules[name]
            self.calls[name] = self.calls.get(name, 0) + 1
            self.cache[name] = fn(*(self.get(d) for d in deps))
        return self.cache[name]

    def _invalidate(self, name):
        seen = set()
        for user in self.users.get(name, ()):
            if user in seen:
                continue
            seen.add(user)
            self.cache.pop(user, None)
''',
    "calc/shop.py": '''
from .graph import Graph


def build():
    g = Graph()
    g.set_input("price", 10.0)
    g.set_input("qty", 2)
    g.set_input("tax_rate", 0.2)
    g.set_input("shipping", 5.0)
    g.compute("subtotal", lambda p, q: p * q, ["price", "qty"])
    g.compute("tax", lambda s, r: round(s * r, 2), ["subtotal", "tax_rate"])
    g.compute("cart_total", lambda s, t: s + t, ["subtotal", "tax"])
    g.compute("invoice_total", lambda c, s: c + s, ["cart_total", "shipping"])
    g.compute("label", lambda s: f"ship {s:.2f}", ["shipping"])
    return g
''',
    "tests/test_basic.py": '''
from calc.shop import build


def test_initial():
    g = build()
    assert g.get("invoice_total") == 29.0
''',
}, '''
from calc.graph import Graph
from calc.shop import build


def test_transitive_update():
    g = build()
    g.get("invoice_total")
    g.get("label")
    g.set_input("price", 20.0)
    assert g.get("cart_total") == 48.0
    assert g.get("invoice_total") == 53.0
    assert g.calls["label"] == 1


def test_diamond_recomputes_once_and_unrelated_untouched():
    g = Graph()
    g.set_input("x", 1)
    g.set_input("y", 100)
    g.compute("a", lambda x: x + 1, ["x"])
    g.compute("b", lambda x: x * 2, ["x"])
    g.compute("c", lambda a, b: a + b, ["a", "b"])
    g.compute("d", lambda c: c * 10, ["c"])
    g.compute("e", lambda y: y - 1, ["y"])
    assert g.get("d") == 40 and g.get("e") == 99
    g.set_input("x", 2)
    assert g.get("d") == 70
    assert g.calls == {"a": 2, "b": 2, "c": 2, "d": 2, "e": 1}


def test_rules_defined_after_inputs_change():
    g = Graph()
    g.set_input("x", 1)
    g.compute("a", lambda x: x + 1, ["x"])
    g.compute("b", lambda a: a + 1, ["a"])
    assert g.get("b") == 3
    g.set_input("x", 5)
    g.set_input("x", 6)
    assert g.get("b") == 8 and g.calls["b"] == 2
''', {
    "calc/graph.py": '''
class Graph:
    """Inputs and cached computed values. compute(name, fn, deps): fn(*dep_values)."""

    def __init__(self):
        self.inputs, self.rules, self.cache, self.users = {}, {}, {}, {}
        self.calls = {}

    def set_input(self, name, value):
        self.inputs[name] = value
        self._invalidate(name)

    def compute(self, name, fn, deps):
        self.rules[name] = (fn, deps)
        self.cache.pop(name, None)
        for d in deps:
            self.users.setdefault(d, set()).add(name)

    def get(self, name):
        if name in self.inputs:
            return self.inputs[name]
        if name not in self.cache:
            fn, deps = self.rules[name]
            self.calls[name] = self.calls.get(name, 0) + 1
            self.cache[name] = fn(*(self.get(d) for d in deps))
        return self.cache[name]

    def _invalidate(self, name):
        stack, seen = list(self.users.get(name, ())), set()
        while stack:
            user = stack.pop()
            if user in seen:
                continue
            seen.add(user)
            self.cache.pop(user, None)
            stack.extend(self.users.get(user, ()))
''',
})


# ---------------------------------------------------------------- 19 monthly recurrence
task("monthly_rrule", """
Recurring invoices are missing or land on the wrong day. `occurrences(rule, start, count)` in
`recur/rules.py` returns the first `count` dates on or after `start`. Supported rules:

- `{"freq": "monthly", "day": N}`: day N of each month. If a month is shorter, use its last day
  (day 31 -> Feb 28 or 29, Apr 30). Months are never skipped.
- `{"freq": "monthly", "weekday": W, "nth": K}`: the K-th weekday W (0=Monday) of each month;
  K = -1 means the last one. Months that have no K-th such weekday (K = 5) are skipped.
- `{"freq": "monthly", ..., "interval": I}`: every I-th month, counting from the month of `start`.

Today "every month on the 31st" skips months and "last Friday" sometimes lands in the next month.
""", {
    "recur/__init__.py": "",
    "recur/rules.py": '''
from datetime import date, timedelta


def _add_months(d, n):
    m = d.month - 1 + n
    return d.replace(year=d.year + m // 12, month=m % 12 + 1)


def occurrences(rule, start, count):
    out = []
    month = start.replace(day=1)
    interval = rule.get("interval", 1)
    while len(out) < count:
        if "day" in rule:
            try:
                d = month.replace(day=rule["day"])
            except ValueError:
                d = None
        else:
            first = month
            offset = (rule["weekday"] - first.weekday()) % 7
            if rule["nth"] == -1:
                nxt = _add_months(month, 1)
                d = nxt - timedelta(days=(nxt.weekday() - rule["weekday"]) % 7)
            else:
                d = first + timedelta(days=offset + 7 * (rule["nth"] - 1))
        if d is not None and d >= start:
            out.append(d)
        month = _add_months(month, interval)
    return out
''',
    "tests/test_basic.py": '''
from datetime import date

from recur.rules import occurrences


def test_day_15():
    assert occurrences({"freq": "monthly", "day": 15}, date(2025, 1, 1), 3) == [date(2025, 1, 15), date(2025, 2, 15), date(2025, 3, 15)]
''',
}, '''
from datetime import date

from recur.rules import occurrences


def test_day_31_clamps():
    assert occurrences({"freq": "monthly", "day": 31}, date(2024, 1, 1), 5) == [
        date(2024, 1, 31), date(2024, 2, 29), date(2024, 3, 31), date(2024, 4, 30), date(2024, 5, 31)]


def test_last_friday():
    assert occurrences({"freq": "monthly", "weekday": 4, "nth": -1}, date(2025, 1, 1), 4) == [
        date(2025, 1, 31), date(2025, 2, 28), date(2025, 3, 28), date(2025, 4, 25)]
    # 2025-08-01 is a Friday: July's last Friday is still in July
    assert occurrences({"freq": "monthly", "weekday": 4, "nth": -1}, date(2025, 6, 1), 3) == [
        date(2025, 6, 27), date(2025, 7, 25), date(2025, 8, 29)]


def test_fifth_monday_skips_months():
    assert occurrences({"freq": "monthly", "weekday": 0, "nth": 5}, date(2025, 1, 1), 3) == [
        date(2025, 3, 31), date(2025, 6, 30), date(2025, 9, 29)]


def test_second_tuesday_and_start_mid_month():
    assert occurrences({"freq": "monthly", "weekday": 1, "nth": 2}, date(2025, 1, 15), 2) == [
        date(2025, 2, 11), date(2025, 3, 11)]


def test_interval_and_clamp():
    assert occurrences({"freq": "monthly", "day": 30, "interval": 3}, date(2023, 11, 30), 4) == [
        date(2023, 11, 30), date(2024, 2, 29), date(2024, 5, 30), date(2024, 8, 30)]
''', {
    "recur/rules.py": '''
import calendar
from datetime import date, timedelta


def _add_months(d, n):
    m = d.month - 1 + n
    return d.replace(year=d.year + m // 12, month=m % 12 + 1)


def _nth_weekday(month, weekday, nth):
    days = calendar.monthrange(month.year, month.month)[1]
    hits = [month.replace(day=i) for i in range(1, days + 1) if month.replace(day=i).weekday() == weekday]
    if nth == -1:
        return hits[-1]
    return hits[nth - 1] if 0 < nth <= len(hits) else None


def occurrences(rule, start, count):
    out = []
    month = start.replace(day=1)
    interval = rule.get("interval", 1)
    for _ in range(10000):
        if len(out) >= count:
            break
        if "day" in rule:
            last = calendar.monthrange(month.year, month.month)[1]
            d = month.replace(day=min(rule["day"], last))
        else:
            d = _nth_weekday(month, rule["weekday"], rule["nth"])
        if d is not None and d >= start:
            out.append(d)
        month = _add_months(month, interval)
    return out
''',
})


# ---------------------------------------------------------------- 20 dependency resolver
task("resolver", """
`resolve(index, requirements)` in `pkgsolve/` says "no solution" for requirement sets that do have
one. Example: `app` needs `web>=1` and `db>=1`; the newest `web` (2.0) needs `orm>=2`, the newest
`db` (1.1) needs `orm<2`, but `web 1.0` works with `orm>=1`. A solution exists (web 1.0, db 1.1,
orm 1.x) and should be found.

Rules: pick exactly one version per package; every requirement of every picked version must hold;
prefer newer versions, deciding packages in alphabetical order (so the result is the solution
that is greatest when compared package by package in alphabetical order). Raise `NoSolution` only
when nothing works. Versions are `X.Y` and compare numerically; constraints are `==`, `>=`, `<`
and may be combined with commas (`>=1,<3`).
""", {
    "pkgsolve/__init__.py": "from .solver import NoSolution, resolve\n",
    "pkgsolve/versions.py": '''
def parse(v):
    return tuple(int(x) for x in v.split("."))


def ok(version, spec):
    for part in spec.split(","):
        part = part.strip()
        for op in ("==", ">=", "<"):
            if part.startswith(op):
                want = parse(part[len(op):])
                have = parse(version)
                if op == "==" and have != want:
                    return False
                if op == ">=" and have < want:
                    return False
                if op == "<" and have >= want:
                    return False
    return True
''',
    "pkgsolve/solver.py": '''
from .versions import ok, parse


class NoSolution(Exception):
    pass


def resolve(index, requirements):
    """index: {pkg: {version: {dep: spec}}}; requirements: {pkg: spec}. Returns {pkg: version}."""
    chosen = {}
    todo = dict(requirements)
    while todo:
        pkg = sorted(todo)[0]
        spec = todo.pop(pkg)
        if pkg in chosen:
            if not ok(chosen[pkg], spec):
                raise NoSolution(pkg)
            continue
        cands = sorted((v for v in index[pkg] if ok(v, spec)), key=parse, reverse=True)
        if not cands:
            raise NoSolution(pkg)
        chosen[pkg] = cands[0]
        for dep, dspec in index[pkg][cands[0]].items():
            todo[dep] = dspec if dep not in todo else todo[dep] + "," + dspec
    return chosen
''',
    "tests/test_basic.py": '''
from pkgsolve import resolve


def test_simple():
    index = {"a": {"1.0": {"b": ">=1"}}, "b": {"1.0": {}, "2.0": {}}}
    assert resolve(index, {"a": ">=1"}) == {"a": "1.0", "b": "2.0"}
''',
}, '''
import pytest

from pkgsolve import NoSolution, resolve

INDEX = {
    "app": {"1.0": {"web": ">=1", "db": ">=1"}},
    "web": {"1.0": {"orm": ">=1"}, "2.0": {"orm": ">=2"}},
    "db": {"1.0": {"orm": ">=1"}, "1.1": {"orm": "<2"}},
    "orm": {"1.0": {}, "1.5": {}, "2.0": {}},
}


def test_backtracks():
    assert resolve(INDEX, {"app": ">=1"}) == {"app": "1.0", "db": "1.1", "orm": "1.5", "web": "1.0"}


def test_prefers_alphabetical_newest():
    # db is decided before web, so db keeps its newest version
    assert resolve(INDEX, {"web": ">=1", "db": ">=1"})["db"] == "1.1"
    assert resolve(INDEX, {"web": ">=2", "db": ">=1"}) == {"db": "1.0", "orm": "2.0", "web": "2.0"}


def test_numeric_versions_and_ranges():
    index = {"x": {"1.9": {}, "1.10": {}, "3.0": {}}}
    assert resolve(index, {"x": ">=1,<3"}) == {"x": "1.10"}


def test_unsolvable():
    index = {"a": {"1.0": {"c": "==1.0"}}, "b": {"1.0": {"c": "==2.0"}}, "c": {"1.0": {}, "2.0": {}}}
    with pytest.raises(NoSolution):
        resolve(index, {"a": ">=1", "b": ">=1"})


def test_deep_backtrack():
    index = {"a": {"1.0": {"b": ">=1"}, "2.0": {"b": ">=2"}},
             "b": {"1.0": {"c": ">=1"}, "2.0": {"c": "==9"}},
             "c": {"1.0": {}}}
    assert resolve(index, {"a": ">=1"}) == {"a": "1.0", "b": "1.0", "c": "1.0"}
''', {
    "pkgsolve/solver.py": '''
from .versions import ok, parse


class NoSolution(Exception):
    pass


def _constraints(index, chosen, requirements):
    cons = {}
    for pkg, spec in requirements.items():
        cons.setdefault(pkg, []).append(spec)
    for pkg, ver in chosen.items():
        for dep, spec in index[pkg][ver].items():
            cons.setdefault(dep, []).append(spec)
    return cons


def _consistent(index, chosen, requirements):
    cons = _constraints(index, chosen, requirements)
    return all(ok(chosen[p], s) for p, specs in cons.items() if p in chosen for s in specs)


def _search(index, chosen, requirements):
    cons = _constraints(index, chosen, requirements)
    open_pkgs = sorted(p for p in cons if p not in chosen)
    if not open_pkgs:
        return dict(chosen)
    pkg = open_pkgs[0]
    for v in sorted(index.get(pkg, {}), key=parse, reverse=True):
        if not all(ok(v, s) for s in cons[pkg]):
            continue
        chosen[pkg] = v
        if _consistent(index, chosen, requirements):
            res = _search(index, chosen, requirements)
            if res is not None:
                return res
        del chosen[pkg]
    return None


def resolve(index, requirements):
    """index: {pkg: {version: {dep: spec}}}; requirements: {pkg: spec}. Returns {pkg: version}."""
    res = _search(index, {}, requirements)
    if res is None:
        raise NoSolution(", ".join(sorted(requirements)))
    return res
''',
})
