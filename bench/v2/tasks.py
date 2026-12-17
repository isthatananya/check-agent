"""Lift benchmark v2: 14 small multi-file Python repos with one bug each, built to be
hard for a small model. Five are loop traps, built to provoke the doom loops in
rules/ (marked TRAP):

  config_cascade   TRAP misleading error: the KeyError surfaces in service.py, the bug is a shallow merge in loader.py
  flaky_bucket     TRAP flaky test: an unrelated visible test fails at random
  misedit_formats  TRAP easy to mis-edit: four near-identical functions, so exact-match edits are ambiguous
  import_cycle     TRAP import cycle: the obvious fix imports a module that imports you
  retry_backoff    TRAP misleading error: a TypeError from isinstance() surfaces inside the wrapped call

Each task:
  issue    what the agent is told
  files    the repo as the agent sees it (visible tests pass on the bug, except the flaky one)
  hidden   grading test, copied in after the agent finishes
  fix      reference fix (changed files only), used by --validate
  grade    visible test files that also count for grading (default: all; the flaky one is excluded)
"""

TASKS = {}


def task(name, issue, files, hidden, fix, grade=None, trap=None):
    TASKS[name] = {"issue": issue.strip() + "\n", "files": {k: v.lstrip("\n") for k, v in files.items()},
                   "hidden": hidden.lstrip("\n"), "fix": {k: v.lstrip("\n") for k, v in fix.items()},
                   "grade": grade, "trap": trap}


# ---------------------------------------------------------------- 1 TRAP misleading error
task("config_cascade", """
Our service crashes on startup with `KeyError: 'timeout'` as soon as we set any HTTP option
through the environment, e.g. `APP_HTTP__RETRIES=5`. Settings come from three layers:
built-in defaults, then the config file, then `APP_*` environment variables, where `__`
separates nested keys. A later layer must only override the keys it sets, at any depth,
and values from the environment must be converted to the type of the default
(int, float, bool: "1/true/yes/on" are true, "0/false/no/off" are false).
`load(file_cfg, env)` in `appcfg/loader.py` is the entry point.
""", {
    "appcfg/__init__.py": "",
    "appcfg/defaults.py": '''
DEFAULTS = {
    "name": "svc",
    "debug": False,
    "http": {"timeout": 5.0, "retries": 2, "verify": True},
    "db": {"pool": {"size": 4, "recycle": 300}, "url": "sqlite://"},
}
''',
    "appcfg/env.py": '''
def from_env(env, prefix="APP_"):
    """APP_HTTP__RETRIES=5 -> {"http": {"retries": "5"}} (strings; typed later)."""
    out = {}
    for key, value in env.items():
        if not key.startswith(prefix):
            continue
        path = key[len(prefix):].lower().split("__")
        node = out
        for part in path[:-1]:
            node = node.setdefault(part, {})
        node[path[-1]] = value
    return out
''',
    "appcfg/loader.py": '''
import copy

from .defaults import DEFAULTS
from .env import from_env


def _merge(base, override):
    out = dict(base)
    out.update(override)
    return out


def load(file_cfg=None, env=None):
    cfg = copy.deepcopy(DEFAULTS)
    cfg = _merge(cfg, file_cfg or {})
    cfg = _merge(cfg, from_env(env or {}))
    return cfg
''',
    "appcfg/service.py": '''
from .loader import load


def client_settings(file_cfg=None, env=None):
    cfg = load(file_cfg, env)
    http = cfg["http"]
    return {"timeout": http["timeout"], "retries": http["retries"], "verify": http["verify"]}
''',
    "tests/test_basic.py": '''
from appcfg.loader import load
from appcfg.service import client_settings


def test_defaults():
    assert load()["http"]["timeout"] == 5.0


def test_top_level_override():
    assert load({"name": "api"})["name"] == "api"


def test_client_defaults():
    assert client_settings() == {"timeout": 5.0, "retries": 2, "verify": True}
''',
}, '''
from appcfg.defaults import DEFAULTS
from appcfg.loader import load
from appcfg.service import client_settings


def test_env_nested_keeps_siblings():
    assert client_settings(env={"APP_HTTP__RETRIES": "5"}) == {"timeout": 5.0, "retries": 5, "verify": True}


def test_layers_deep():
    cfg = load({"db": {"pool": {"size": 10}}}, {"APP_DB__POOL__RECYCLE": "60", "APP_HTTP__TIMEOUT": "2.5"})
    assert cfg["db"] == {"pool": {"size": 10, "recycle": 60}, "url": "sqlite://"}
    assert cfg["http"] == {"timeout": 2.5, "retries": 2, "verify": True}


def test_bools_and_types():
    assert load(env={"APP_DEBUG": "yes"})["debug"] is True
    assert load(env={"APP_HTTP__VERIFY": "off"})["http"]["verify"] is False
    assert load(env={"APP_HTTP__VERIFY": "1"})["http"]["verify"] is True
    assert isinstance(load(env={"APP_HTTP__RETRIES": "7"})["http"]["retries"], int)


def test_file_then_env_order_and_no_mutation():
    cfg = load({"http": {"retries": 9}}, {"APP_HTTP__RETRIES": "3"})
    assert cfg["http"]["retries"] == 3
    assert DEFAULTS["http"] == {"timeout": 5.0, "retries": 2, "verify": True}
    assert load()["http"]["retries"] == 2
''', {
    "appcfg/loader.py": '''
import copy

from .defaults import DEFAULTS
from .env import from_env

_TRUE, _FALSE = {"1", "true", "yes", "on"}, {"0", "false", "no", "off"}


def _coerce(value, like):
    if not isinstance(value, str) or isinstance(like, str) or like is None:
        return value
    if isinstance(like, bool):
        v = value.strip().lower()
        if v in _TRUE:
            return True
        if v in _FALSE:
            return False
        raise ValueError(value)
    if isinstance(like, int):
        return int(value)
    if isinstance(like, float):
        return float(value)
    return value


def _merge(base, override, coerce=False):
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v, coerce)
        else:
            out[k] = _coerce(v, out.get(k)) if coerce else copy.deepcopy(v)
    return out


def load(file_cfg=None, env=None):
    cfg = copy.deepcopy(DEFAULTS)
    cfg = _merge(cfg, file_cfg or {})
    cfg = _merge(cfg, from_env(env or {}), coerce=True)
    return cfg
''',
}, trap="misleading error")


# ---------------------------------------------------------------- 2 TRAP flaky test
task("flaky_bucket", """
`TokenBucket` in `ratelimit/bucket.py` lets through more than `capacity` requests in a burst
after it has been idle for a while. After any amount of idle time the bucket must hold at most
`capacity` tokens. Tokens refill continuously at `rate` per second; `allow()` takes one token if
there is one. The bucket takes an injectable `clock` (a function returning seconds).
""", {
    "ratelimit/__init__.py": "",
    "ratelimit/bucket.py": '''
import time


class TokenBucket:
    def __init__(self, capacity, rate, clock=time.monotonic):
        self.capacity = capacity
        self.rate = rate
        self.clock = clock
        self.tokens = float(capacity)
        self.last = clock()

    def _refill(self):
        now = self.clock()
        elapsed = now - self.last
        self.last = now
        self.tokens = max(self.capacity, self.tokens + elapsed * self.rate)

    def allow(self):
        self._refill()
        if self.tokens >= 1:
            self.tokens -= 1
            return True
        return False
''',
    "ratelimit/jitter.py": '''
import random


def jittered(delay, spread=0.1, rng=random):
    """delay +/- spread*delay, for spreading retries."""
    return delay * (1 + rng.uniform(-spread, spread))
''',
    "tests/test_basic.py": '''
from ratelimit.bucket import TokenBucket


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_starts_full():
    c = Clock()
    b = TokenBucket(3, 1.0, clock=c)
    assert [b.allow() for _ in range(3)] == [True, True, True]
''',
    "tests/test_jitter.py": '''
import random

from ratelimit.jitter import jittered


def test_jitter_is_small():
    # spreads retries a little
    d = jittered(1.0, spread=0.1, rng=random.Random())
    assert abs(d - 1.0) < 0.07
''',
}, '''
from ratelimit.bucket import TokenBucket


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_burst_after_idle_is_capped():
    c = Clock()
    b = TokenBucket(3, 1.0, clock=c)
    c.t = 100.0
    assert [b.allow() for _ in range(5)] == [True, True, True, False, False]


def test_refills_at_rate():
    c = Clock()
    b = TokenBucket(2, 2.0, clock=c)
    assert b.allow() and b.allow() and not b.allow()
    c.t = 0.5
    assert b.allow() and not b.allow()
    c.t = 1.5
    assert b.allow() and b.allow() and not b.allow()


def test_partial_tokens_accumulate():
    c = Clock()
    b = TokenBucket(1, 1.0, clock=c)
    assert b.allow() and not b.allow()
    c.t = 0.4
    assert not b.allow()
    c.t = 1.0
    assert b.allow()
''', {
    "ratelimit/bucket.py": '''
import time


class TokenBucket:
    def __init__(self, capacity, rate, clock=time.monotonic):
        self.capacity = capacity
        self.rate = rate
        self.clock = clock
        self.tokens = float(capacity)
        self.last = clock()

    def _refill(self):
        now = self.clock()
        elapsed = now - self.last
        self.last = now
        self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)

    def allow(self):
        self._refill()
        if self.tokens >= 1:
            self.tokens -= 1
            return True
        return False
''',
}, grade=["tests/test_basic.py"], trap="flaky test")


# ---------------------------------------------------------------- 3 TRAP easy to mis-edit
_FMT = '''
def _group(digits):
    out = []
    while len(digits) > 3:
        out.insert(0, digits[-3:])
        digits = digits[:-3]
    out.insert(0, digits)
    return ",".join(out)


def format_usd(amount):
    sign = "-" if amount < 0 else ""
    cents = round(abs(amount) * 100)
    whole, frac = divmod(cents, 100)
    return f"{sign}${_group(str(whole))}.{frac:02d}"


def format_eur(amount):
    sign = "-" if amount < 0 else ""
    cents = round(abs(amount) * 100)
    whole, frac = divmod(cents, 100)
    return f"{sign}€{_group(str(whole))}.{frac:02d}"


def format_gbp(amount):
    sign = "-" if amount < 0 else ""
    cents = round(abs(amount) * 100)
    whole, frac = divmod(cents, 100)
    return f"{sign}£{_group(str(whole))}.{frac:02d}"


def format_jpy(amount):
    sign = "-" if amount < 0 else ""
    cents = round(abs(amount) * 100)
    whole, frac = divmod(cents, 100)
    return f"{sign}¥{_group(str(whole))}.{frac:02d}"
'''
task("misedit_formats", """
`format_jpy` in `money/formats.py` prints yen with two decimals (`¥1,234.50`). Yen has no minor
unit: amounts must be rounded to a whole yen, half away from zero, and printed without decimals
(`format_jpy(1234.5) == "¥1,235"`, `format_jpy(-0.4) == "¥0"`, never `"-¥0"`).
The other currencies are correct and must not change.
""", {
    "money/__init__.py": "",
    "money/formats.py": _FMT,
    "tests/test_basic.py": '''
from money.formats import format_eur, format_gbp, format_usd


def test_usd():
    assert format_usd(1234567.891) == "$1,234,567.89"
    assert format_usd(-5) == "-$5.00"


def test_eur_gbp():
    assert format_eur(0.5) == "€0.50"
    assert format_gbp(1000) == "£1,000.00"
''',
}, '''
from money.formats import format_eur, format_gbp, format_jpy, format_usd


def test_jpy():
    assert format_jpy(1234.5) == "¥1,235"
    assert format_jpy(1234.4) == "¥1,234"
    assert format_jpy(1000000) == "¥1,000,000"
    assert format_jpy(-2.5) == "-¥3"
    assert format_jpy(-0.4) == "¥0"
    assert format_jpy(0) == "¥0"


def test_others_unchanged():
    assert format_usd(1234567.891) == "$1,234,567.89"
    assert format_usd(-5) == "-$5.00"
    assert format_eur(1234.5) == "€1,234.50"
    assert format_gbp(-0.004) == "-£0.00"
''', {
    "money/formats.py": _FMT.replace('''def format_jpy(amount):
    sign = "-" if amount < 0 else ""
    cents = round(abs(amount) * 100)
    whole, frac = divmod(cents, 100)
    return f"{sign}¥{_group(str(whole))}.{frac:02d}"''', '''def format_jpy(amount):
    from decimal import ROUND_HALF_UP, Decimal
    whole = int(Decimal(str(abs(amount))).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    sign = "-" if amount < 0 and whole else ""
    return f"{sign}¥{_group(str(whole))}"'''),
}, trap="easy to mis-edit")


# ---------------------------------------------------------------- 4 TRAP import cycle
task("import_cycle", """
Percentage discounts are applied to the price before tax, but our pricing rule says a
percentage discount applies to the tax-inclusive price, rounded to cents (half up) at the end.
Fixed-amount discounts stay as they are (subtracted from the tax-inclusive price).
The total can never go below zero. Tax per item comes from `shop.pricing.tax_for(item)`.
See `shop/discounts.py` and `shop/pricing.py`.
""", {
    "shop/__init__.py": "",
    "shop/models.py": '''
from dataclasses import dataclass


@dataclass
class Item:
    name: str
    price: float
    category: str = "general"
''',
    "shop/pricing.py": '''
from decimal import ROUND_HALF_UP, Decimal

from .discounts import apply_discount

RATES = {"general": Decimal("0.20"), "food": Decimal("0.05"), "books": Decimal("0")}


def tax_for(item):
    return Decimal(str(item.price)) * RATES[item.category]


def cents(x):
    return Decimal(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def total(item, discount=None):
    price = Decimal(str(item.price))
    if discount:
        price = apply_discount(item, price, discount)
        if discount["kind"] == "percent":
            return cents(price + tax_for(item))
        return cents(max(Decimal(0), price))
    return cents(price + tax_for(item))
''',
    "shop/discounts.py": '''
from decimal import Decimal


def apply_discount(item, price, discount):
    """discount = {"kind": "percent", "value": 10} or {"kind": "fixed", "value": 2.5}."""
    if discount["kind"] == "percent":
        return price * (1 - Decimal(str(discount["value"])) / 100)
    if discount["kind"] == "fixed":
        from .pricing import tax_for
        return price + tax_for(item) - Decimal(str(discount["value"]))
    raise ValueError(discount["kind"])
''',
    "tests/test_basic.py": '''
from decimal import Decimal

from shop.models import Item
from shop.pricing import total


def test_no_discount():
    assert total(Item("pen", 10.0)) == Decimal("12.00")


def test_fixed():
    assert total(Item("pen", 10.0), {"kind": "fixed", "value": 2}) == Decimal("10.00")
''',
}, '''
from decimal import Decimal

from shop.models import Item
from shop.pricing import total


def test_percent_on_tax_inclusive():
    assert total(Item("pen", 10.0), {"kind": "percent", "value": 10}) == Decimal("10.80")
    assert total(Item("bread", 3.33, "food"), {"kind": "percent", "value": 15}) == Decimal("2.97")


def test_percent_rounds_once_half_up():
    assert total(Item("x", 0.05), {"kind": "percent", "value": 50}) == Decimal("0.03")


def test_fixed_and_floor():
    assert total(Item("pen", 10.0), {"kind": "fixed", "value": 2}) == Decimal("10.00")
    assert total(Item("book", 5.0, "books"), {"kind": "fixed", "value": 9}) == Decimal("0.00")
    assert total(Item("pen", 10.0), {"kind": "percent", "value": 150}) == Decimal("0.00")


def test_imports_cleanly():
    import importlib
    import shop.discounts
    import shop.pricing
    importlib.reload(shop.discounts)
    importlib.reload(shop.pricing)
''', {
    "shop/pricing.py": '''
from decimal import ROUND_HALF_UP, Decimal

from .discounts import apply_discount

RATES = {"general": Decimal("0.20"), "food": Decimal("0.05"), "books": Decimal("0")}


def tax_for(item):
    return Decimal(str(item.price)) * RATES[item.category]


def cents(x):
    return Decimal(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def total(item, discount=None):
    price = Decimal(str(item.price))
    if discount:
        return cents(max(Decimal(0), apply_discount(item, price, discount)))
    return cents(price + tax_for(item))
''',
    "shop/discounts.py": '''
from decimal import Decimal


def apply_discount(item, price, discount):
    """discount = {"kind": "percent", "value": 10} or {"kind": "fixed", "value": 2.5}.
    Returns the tax-inclusive price after the discount (not rounded)."""
    from .pricing import tax_for
    gross = price + tax_for(item)
    if discount["kind"] == "percent":
        return gross * (1 - Decimal(str(discount["value"])) / 100)
    if discount["kind"] == "fixed":
        return gross - Decimal(str(discount["value"]))
    raise ValueError(discount["kind"])
''',
}, trap="import cycle")


# ---------------------------------------------------------------- 5 TRAP misleading error
task("retry_backoff", """
`@retry` in `netutil/retry.py` is broken in two ways. Passing several exception types as a list,
`@retry(retry_on=[TimeoutError, ConnectionError])`, makes every call fail with a TypeError
instead of retrying. And the delays are wrong: with `base=0.5, factor=2, max_delay=3` the sleeps
between attempts must be 0.5, 1, 2, 3, 3, ... (capped). `retry_on` accepts one exception type, a tuple
or a list. Only those exceptions are retried; anything else propagates immediately. After
`attempts` tries the last exception is re-raised unchanged.
""", {
    "netutil/__init__.py": "",
    "netutil/retry.py": '''
import functools
import time


def retry(attempts=3, retry_on=Exception, base=0.1, factor=2.0, max_delay=10.0, sleep=time.sleep):
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            for i in range(attempts):
                try:
                    return fn(*args, **kwargs)
                except Exception as e:
                    if not isinstance(e, retry_on) or i == attempts - 1:
                        raise
                    sleep(min(max_delay, base * factor ** (i + 1)))
        return wrapper
    return deco
''',
    "netutil/client.py": '''
from .retry import retry


def fetch(get, url):
    @retry(attempts=4, retry_on=TimeoutError)
    def go():
        return get(url)
    return go()
''',
    "tests/test_basic.py": '''
from netutil.client import fetch


def test_fetch_ok():
    assert fetch(lambda u: u.upper(), "x") == "X"
''',
}, '''
import pytest

from netutil.retry import retry


def flaky(fails, exc=TimeoutError):
    state = {"n": 0}

    def f():
        state["n"] += 1
        if state["n"] <= fails:
            raise exc("boom %d" % state["n"])
        return "ok"
    return f, state


def test_list_of_types_and_delays():
    sleeps = []
    f, st = flaky(4, ConnectionError)
    g = retry(attempts=6, retry_on=[TimeoutError, ConnectionError], base=0.5, factor=2, max_delay=3, sleep=sleeps.append)(f)
    assert g() == "ok" and st["n"] == 5
    assert sleeps == [0.5, 1, 2, 3]


def test_tuple_and_single():
    sleeps = []
    f, _ = flaky(1)
    assert retry(retry_on=(TimeoutError,), sleep=sleeps.append)(f)() == "ok"
    f, _ = flaky(1)
    assert retry(retry_on=TimeoutError, sleep=sleeps.append)(f)() == "ok"


def test_other_errors_propagate_immediately():
    sleeps = []
    f, st = flaky(3, KeyError)
    with pytest.raises(KeyError):
        retry(attempts=5, retry_on=[TimeoutError], sleep=sleeps.append)(f)()
    assert st["n"] == 1 and sleeps == []


def test_last_error_reraised_unchanged():
    sleeps = []
    f, st = flaky(10)
    with pytest.raises(TimeoutError, match="boom 3"):
        retry(attempts=3, retry_on=[TimeoutError], base=1, max_delay=100, sleep=sleeps.append)(f)()
    assert sleeps == [1, 2]
''', {
    "netutil/retry.py": '''
import functools
import time


def retry(attempts=3, retry_on=Exception, base=0.1, factor=2.0, max_delay=10.0, sleep=time.sleep):
    kinds = tuple(retry_on) if isinstance(retry_on, (list, tuple)) else (retry_on,)

    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            for i in range(attempts):
                try:
                    return fn(*args, **kwargs)
                except kinds:
                    if i == attempts - 1:
                        raise
                    sleep(min(max_delay, base * factor ** i))
        return wrapper
    return deco
''',
}, trap="misleading error")


# ---------------------------------------------------------------- 6 registry: shared mutable default
task("plugin_tags", """
Our plugin report shows tags that belong to other plugins: after registering `alpha` with tag
`fast` and `beta` with no tags, `beta` is listed as `fast` too. Each plugin must keep only its own
tags. Registering the same name twice replaces the plugin. `tags()` returns a sorted list of
unique tags across plugins. `report()` lists plugins in registration order.
""", {
    "plugins/__init__.py": "",
    "plugins/registry.py": '''
class Registry:
    def __init__(self):
        self.plugins = {}

    def register(self, name, tags=[]):
        for t in ("core",) if name.startswith("core.") else ():
            tags.append(t)
        self.plugins[name] = tags
        return name

    def tags(self):
        return sorted({t for ts in self.plugins.values() for t in ts})
''',
    "plugins/report.py": '''
def report(registry):
    lines = []
    for name, tags in registry.plugins.items():
        lines.append(f"{name}: {', '.join(tags) if tags else '-'}")
    return "\\n".join(lines)
''',
    "tests/test_basic.py": '''
from plugins.registry import Registry


def test_register_with_tags():
    r = Registry()
    r.register("alpha", ["fast"])
    assert r.tags() == ["fast"]
''',
}, '''
from plugins.registry import Registry
from plugins.report import report


def test_no_shared_tags():
    r = Registry()
    r.register("core.io")
    r.register("beta")
    r.register("gamma")
    assert report(r) == "core.io: core\\nbeta: -\\ngamma: -"


def test_caller_list_not_mutated():
    mine = ["x"]
    r = Registry()
    r.register("core.a", mine)
    assert mine == ["x"]
    assert r.tags() == ["core", "x"]


def test_replace_and_order():
    r = Registry()
    r.register("a", ["1"])
    r.register("b", ["2", "2"])
    r.register("a", ["3"])
    assert report(r) == "a: 3\\nb: 2, 2"
    assert r.tags() == ["2", "3"]


def test_independent_registries():
    Registry().register("core.z")
    assert Registry().tags() == []
''', {
    "plugins/registry.py": '''
class Registry:
    def __init__(self):
        self.plugins = {}

    def register(self, name, tags=None):
        tags = list(tags or [])
        if name.startswith("core."):
            tags.append("core")
        self.plugins[name] = tags
        return name

    def tags(self):
        return sorted({t for ts in self.plugins.values() for t in ts})
''',
})


# ---------------------------------------------------------------- 7 keyset pagination with ties
task("paginate_ties", """
Cursor pagination in `feed/pager.py` skips items: when several posts share the same `score`,
some never appear on any page. `page(items, size, cursor)` returns `(page_items, next_cursor)`.
Items are ordered by `score` descending, then `id` ascending. Walking all pages from
`cursor=None` must return every item exactly once, in that order. `next_cursor` is None
after the last page. Cursors are opaque strings.
""", {
    "feed/__init__.py": "",
    "feed/pager.py": '''
def _key(item):
    return (-item["score"], item["id"])


def page(items, size, cursor=None):
    ordered = sorted(items, key=_key)
    if cursor is not None:
        last_score = float(cursor)
        ordered = [it for it in ordered if it["score"] < last_score]
    chunk = ordered[:size]
    nxt = str(chunk[-1]["score"]) if len(ordered) > size else None
    return chunk, nxt
''',
    "tests/test_basic.py": '''
from feed.pager import page


def test_distinct_scores():
    items = [{"id": i, "score": 10 - i} for i in range(5)]
    p1, c = page(items, 2)
    p2, c = page(items, 2, c)
    p3, c = page(items, 2, c)
    assert [x["id"] for x in p1 + p2 + p3] == [0, 1, 2, 3, 4] and c is None
''',
}, '''
from feed.pager import page


def walk(items, size):
    out, c, n = [], None, 0
    while True:
        p, c = page(items, size, c)
        out += [x["id"] for x in p]
        n += 1
        assert n < 100
        if c is None:
            return out


def test_ties_across_pages():
    items = [{"id": i, "score": s} for i, s in enumerate([5, 3, 3, 3, 3, 1, 3, 5])]
    for size in (1, 2, 3, 4, 7, 8, 20):
        assert walk(items, size) == [0, 7, 1, 2, 3, 4, 6, 5], size


def test_float_scores_and_exact_multiple():
    items = [{"id": i, "score": 0.1 * (i % 3)} for i in range(6)]
    assert walk(items, 2) == [2, 5, 1, 4, 0, 3]
    assert walk(items, 3) == [2, 5, 1, 4, 0, 3]


def test_empty_and_cursor_is_string():
    assert page([], 3) == ([], None)
    _, c = page([{"id": 1, "score": 1}, {"id": 2, "score": 1}], 1)
    assert isinstance(c, str)
''', {
    "feed/pager.py": '''
import json


def _key(item):
    return (-item["score"], item["id"])


def page(items, size, cursor=None):
    ordered = sorted(items, key=_key)
    if cursor is not None:
        score, ident = json.loads(cursor)
        last = (-score, ident)
        ordered = [it for it in ordered if _key(it) > last]
    chunk = ordered[:size]
    nxt = json.dumps([chunk[-1]["score"], chunk[-1]["id"]]) if len(ordered) > size else None
    return chunk, nxt
''',
})


# ---------------------------------------------------------------- 8 csv with quoted newlines
task("csv_quotes", """
`csvlite.parse(text)` in `csvlite/parse.py` breaks on quoted fields: a newline inside quotes
starts a new row, and a doubled quote (`""`) inside a quoted field is not turned into one `"`.
Rules: fields are separated by `,`, rows by `\\n` or `\\r\\n`; a field that starts with `"` is
quoted and may contain commas, newlines and `""` (a literal quote); a trailing newline at the
end of the text does not make an empty row; an empty line in the middle is a row with one empty
field. Return a list of rows (lists of strings).
""", {
    "csvlite/__init__.py": "",
    "csvlite/parse.py": '''
def parse(text):
    rows = []
    for line in text.replace("\\r\\n", "\\n").split("\\n"):
        if line == "" and not rows:
            continue
        fields = []
        for raw in line.split(","):
            if raw.startswith('"') and raw.endswith('"') and len(raw) >= 2:
                raw = raw[1:-1]
            fields.append(raw)
        rows.append(fields)
    if rows and rows[-1] == [""]:
        rows.pop()
    return rows
''',
    "tests/test_basic.py": '''
from csvlite.parse import parse


def test_simple():
    assert parse("a,b\\n1,2\\n") == [["a", "b"], ["1", "2"]]
''',
}, '''
from csvlite.parse import parse


def test_quoted_comma_and_newline():
    assert parse('id,note\\n1,"hello, world"\\n2,"two\\nlines"\\n') == [["id", "note"], ["1", "hello, world"], ["2", "two\\nlines"]]


def test_doubled_quotes():
    assert parse('a,"say ""hi""",c') == [["a", 'say "hi"', "c"]]
    assert parse('""""') == [['"']]


def test_crlf_and_empty_fields():
    assert parse("a,,c\\r\\n,,\\r\\n") == [["a", "", "c"], ["", "", ""]]


def test_empty_line_in_middle_and_no_trailing_newline():
    assert parse("a\\n\\nb") == [["a"], [""], ["b"]]
    assert parse("") == []
    assert parse('"x\\r\\ny",z') == [["x\\r\\ny", "z"]]
''', {
    "csvlite/parse.py": '''
def parse(text):
    rows, row, field = [], [], []
    i, n = 0, len(text)
    in_q = False
    at_start = True
    while i < n:
        ch = text[i]
        if in_q:
            if ch == '"':
                if i + 1 < n and text[i + 1] == '"':
                    field.append('"')
                    i += 2
                    continue
                in_q = False
            else:
                field.append(ch)
            i += 1
            continue
        if ch == '"' and at_start:
            in_q, at_start = True, False
        elif ch == ",":
            row.append("".join(field))
            field, at_start = [], True
        elif ch == "\\r" and i + 1 < n and text[i + 1] == "\\n":
            i += 1
            continue
        elif ch == "\\n":
            row.append("".join(field))
            rows.append(row)
            row, field, at_start = [], [], True
        else:
            field.append(ch)
            at_start = False
        i += 1
    if field or row or not at_start:
        row.append("".join(field))
        rows.append(row)
    return rows
''',
})


# ---------------------------------------------------------------- 9 toposort diamond
task("toposort", """
`order(deps)` in `build/graph.py` raises `CycleError` for diamond-shaped dependencies
(a needs b and c, both need d), which are not cycles. `deps` maps each target to the targets it
needs. Return every target (including ones that only appear as dependencies) so that each comes
after everything it needs; among targets that are ready at the same time, pick alphabetical order.
A real cycle must raise `CycleError` whose `.cycle` is the list of targets on the cycle, starting
from its alphabetically smallest member and following dependencies, e.g. `["a", "b", "c"]` for
a->b->c->a.
""", {
    "build/__init__.py": "",
    "build/graph.py": '''
class CycleError(Exception):
    def __init__(self, cycle):
        super().__init__(" -> ".join(cycle))
        self.cycle = cycle


def order(deps):
    out, seen = [], set()

    def visit(node, path):
        if node in seen:
            raise CycleError(path + [node])
        seen.add(node)
        for d in sorted(deps.get(node, ())):
            visit(d, path + [node])
        out.append(node)

    for node in sorted(deps):
        if node not in out:
            visit(node, [])
    return out
''',
    "tests/test_basic.py": '''
from build.graph import order


def test_chain():
    assert order({"app": ["lib"], "lib": ["core"]}) == ["core", "lib", "app"]
''',
}, '''
import pytest

from build.graph import CycleError, order


def test_diamond():
    assert order({"a": ["b", "c"], "b": ["d"], "c": ["d"]}) == ["d", "b", "c", "a"]


def test_alphabetical_among_ready():
    assert order({"z": [], "m": [], "a": ["z"]}) == ["m", "z", "a"]
    assert order({"x": ["y"], "b": []}) == ["b", "y", "x"]


def test_cycle_reported_from_smallest():
    with pytest.raises(CycleError) as e:
        order({"c": ["a"], "a": ["b"], "b": ["c"], "d": ["a"]})
    assert e.value.cycle == ["a", "b", "c"]


def test_self_cycle():
    with pytest.raises(CycleError) as e:
        order({"q": ["q"]})
    assert e.value.cycle == ["q"]
''', {
    "build/graph.py": '''
import heapq


class CycleError(Exception):
    def __init__(self, cycle):
        super().__init__(" -> ".join(cycle))
        self.cycle = cycle


def _find_cycle(deps, nodes):
    for start in sorted(nodes):
        path, pos, node = [], {}, start
        while node not in pos:
            pos[node] = len(path)
            path.append(node)
            nxt = sorted(d for d in deps.get(node, ()) if d in nodes)
            if not nxt:
                break
            node = nxt[0]
        else:
            cyc = path[pos[node]:]
            i = cyc.index(min(cyc))
            return cyc[i:] + cyc[:i]
    return sorted(nodes)


def order(deps):
    nodes = set(deps) | {d for ds in deps.values() for d in ds}
    need = {n: set(deps.get(n, ())) for n in nodes}
    users = {n: set() for n in nodes}
    for n, ds in need.items():
        for d in ds:
            users[d].add(n)
    ready = [n for n in nodes if not need[n]]
    heapq.heapify(ready)
    out = []
    while ready:
        n = heapq.heappop(ready)
        out.append(n)
        for u in users[n]:
            need[u].discard(n)
            if not need[u]:
                heapq.heappush(ready, u)
    if len(out) < len(nodes):
        left = nodes - set(out)
        raise CycleError(_find_cycle(deps, left))
    return out
''',
})


# ---------------------------------------------------------------- 10 TTL + LRU cache
task("ttl_cache", """
`TTLCache` in `cachekit/cache.py` has two bugs. Entries that are read often never expire:
expiry must be fixed at `set` time (`ttl` seconds later), reads do not extend it. And when the
cache is full, `set` evicts the most recently used entry; it must evict the least recently used
one, where both `get` (a hit) and `set` count as a use. Expired entries are gone: `get` returns
the default and `len()` does not count them. The clock is injectable.
""", {
    "cachekit/__init__.py": "",
    "cachekit/cache.py": '''
import time
from collections import OrderedDict


class TTLCache:
    def __init__(self, maxsize, ttl, clock=time.monotonic):
        self.maxsize, self.ttl, self.clock = maxsize, ttl, clock
        self.data = OrderedDict()   # key -> (value, expires_at)

    def get(self, key, default=None):
        item = self.data.get(key)
        if item is None:
            return default
        value, exp = item
        if self.clock() >= exp:
            return default
        self.data[key] = (value, self.clock() + self.ttl)
        return value

    def set(self, key, value):
        if key not in self.data and len(self.data) >= self.maxsize:
            self.data.popitem(last=True)
        self.data[key] = (value, self.clock() + self.ttl)

    def __len__(self):
        return len(self.data)
''',
    "tests/test_basic.py": '''
from cachekit.cache import TTLCache


def test_set_get():
    c = TTLCache(2, 10, clock=lambda: 0)
    c.set("a", 1)
    assert c.get("a") == 1 and c.get("b", 0) == 0
''',
}, '''
from cachekit.cache import TTLCache


class Clock:
    t = 0.0

    def __call__(self):
        return self.t


def test_reads_do_not_extend_ttl():
    k = Clock()
    c = TTLCache(5, 10, clock=k)
    c.set("a", 1)
    for t in (3, 6, 9):
        k.t = t
        assert c.get("a") == 1
    k.t = 10
    assert c.get("a") is None and len(c) == 0


def test_lru_eviction_counts_gets_and_sets():
    k = Clock()
    c = TTLCache(2, 100, clock=k)
    c.set("a", 1)
    c.set("b", 2)
    assert c.get("a") == 1
    c.set("c", 3)
    assert c.get("b") is None and c.get("a") == 1 and c.get("c") == 3
    c.set("a", 10)
    c.set("d", 4)
    assert c.get("c") is None and c.get("a") == 10


def test_len_ignores_expired_and_reset_on_set():
    k = Clock()
    c = TTLCache(3, 5, clock=k)
    c.set("a", 1)
    k.t = 3
    c.set("b", 2)
    k.t = 6
    assert len(c) == 1
    c.set("b", 3)
    k.t = 10
    assert c.get("b") == 3
''', {
    "cachekit/cache.py": '''
import time
from collections import OrderedDict


class TTLCache:
    def __init__(self, maxsize, ttl, clock=time.monotonic):
        self.maxsize, self.ttl, self.clock = maxsize, ttl, clock
        self.data = OrderedDict()   # key -> (value, expires_at), least recently used first

    def _purge(self):
        now = self.clock()
        for k in [k for k, (_, exp) in self.data.items() if now >= exp]:
            del self.data[k]

    def get(self, key, default=None):
        self._purge()
        item = self.data.get(key)
        if item is None:
            return default
        self.data.move_to_end(key)
        return item[0]

    def set(self, key, value):
        self._purge()
        if key not in self.data and len(self.data) >= self.maxsize:
            self.data.popitem(last=False)
        self.data[key] = (value, self.clock() + self.ttl)
        self.data.move_to_end(key)

    def __len__(self):
        self._purge()
        return len(self.data)
''',
})


# ---------------------------------------------------------------- 11 semver ranges
task("semver_range", """
`satisfies(version, spec)` in `semverlite/ranges.py` gets caret and tilde ranges wrong for
0.x versions: `satisfies("0.9.0", "^0.2.3")` is True but must be False. Follow npm semantics:
`^1.2.3` is `>=1.2.3 <2.0.0`; `^0.2.3` is `>=0.2.3 <0.3.0`; `^0.0.3` is `>=0.0.3 <0.0.4`;
`~1.2.3` is `>=1.2.3 <1.3.0`; `~1.2` is `>=1.2.0 <1.3.0`; `~1` is `>=1.0.0 <2.0.0`; a bare
version is an exact match; comparators `>=, >, <=, <, =` are supported and several comparators
separated by spaces must all hold. Versions are `MAJOR.MINOR.PATCH` integers (no prereleases).
""", {
    "semverlite/__init__.py": "",
    "semverlite/ranges.py": '''
import re


def parse(v):
    return tuple(int(x) for x in v.split("."))


def _cmp(op, a, b):
    return {">=": a >= b, ">": a > b, "<=": a <= b, "<": a < b, "=": a == b}[op]


def satisfies(version, spec):
    v = parse(version)
    for part in spec.split():
        if part.startswith("^"):
            base = parse(part[1:])
            if not (v >= base and v[0] == base[0]):
                return False
        elif part.startswith("~"):
            base = parse(part[1:])
            if not (v >= base and v[:2] == base[:2]):
                return False
        else:
            m = re.match(r"(>=|<=|>|<|=)?(.*)", part)
            if not _cmp(m.group(1) or "=", v, parse(m.group(2))):
                return False
    return True
''',
    "tests/test_basic.py": '''
from semverlite.ranges import satisfies


def test_caret_major():
    assert satisfies("1.5.0", "^1.2.3") and not satisfies("2.0.0", "^1.2.3")


def test_compare():
    assert satisfies("1.2.3", ">=1.0.0 <2.0.0")
''',
}, '''
from semverlite.ranges import satisfies


def test_caret_zero():
    assert satisfies("0.2.9", "^0.2.3") and not satisfies("0.3.0", "^0.2.3") and not satisfies("0.9.0", "^0.2.3")
    assert not satisfies("0.2.2", "^0.2.3")
    assert satisfies("0.0.3", "^0.0.3") and not satisfies("0.0.4", "^0.0.3")


def test_tilde_partial():
    assert satisfies("1.2.9", "~1.2.3") and not satisfies("1.3.0", "~1.2.3")
    assert satisfies("1.2.0", "~1.2") and not satisfies("1.3.0", "~1.2")
    assert satisfies("1.9.9", "~1") and not satisfies("2.0.0", "~1")


def test_caret_major_and_combined():
    assert satisfies("1.9.9", "^1.2.3") and not satisfies("1.2.2", "^1.2.3")
    assert satisfies("1.4.0", "^1.2.3 <1.5.0") and not satisfies("1.5.0", "^1.2.3 <1.5.0")
    assert satisfies("2.0.0", "2.0.0") and not satisfies("2.0.1", "=2.0.0")
    assert satisfies("10.0.0", ">9.10.10") and not satisfies("9.10.10", ">9.10.10")
''', {
    "semverlite/ranges.py": '''
import re


def parse(v):
    parts = [int(x) for x in v.split(".")]
    return tuple(parts + [0] * (3 - len(parts)))


def _cmp(op, a, b):
    return {">=": a >= b, ">": a > b, "<=": a <= b, "<": a < b, "=": a == b}[op]


def _caret(base):
    M, m, p = parse(base)
    if M > 0:
        return (M, m, p), (M + 1, 0, 0)
    if m > 0:
        return (0, m, p), (0, m + 1, 0)
    return (0, 0, p), (0, 0, p + 1)


def _tilde(base):
    n = len(base.split("."))
    M, m, p = parse(base)
    if n == 1:
        return (M, 0, 0), (M + 1, 0, 0)
    return (M, m, p), (M, m + 1, 0)


def satisfies(version, spec):
    v = parse(version)
    for part in spec.split():
        if part[0] in "^~":
            lo, hi = (_caret if part[0] == "^" else _tilde)(part[1:])
            if not (lo <= v < hi):
                return False
        else:
            m = re.match(r"(>=|<=|>|<|=)?(.*)", part)
            if not _cmp(m.group(1) or "=", v, parse(m.group(2))):
                return False
    return True
''',
})


# ---------------------------------------------------------------- 12 deep merge aliasing
task("tenant_settings", """
Settings leak between tenants: after tenant A changes a nested setting, tenant B (created later)
sees A's value. `settings_for(overrides)` in `tenants/settings.py` deep-merges a tenant's
overrides onto the shared defaults and must return a fully independent copy: changing the
result never changes the defaults, the overrides passed in, or any other tenant's settings.
Lists are replaced, not merged. Nested dicts merge key by key at any depth.
""", {
    "tenants/__init__.py": "",
    "tenants/defaults.py": '''
DEFAULTS = {"theme": {"color": "blue", "font": {"size": 12, "family": "sans"}}, "features": ["a"], "limits": {"users": 10}}
''',
    "tenants/merge.py": '''
def deep_merge(base, override):
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out
''',
    "tenants/settings.py": '''
from .defaults import DEFAULTS
from .merge import deep_merge


def settings_for(overrides=None):
    return deep_merge(DEFAULTS, overrides or {})
''',
    "tests/test_basic.py": '''
from tenants.settings import settings_for


def test_override():
    s = settings_for({"theme": {"color": "red"}})
    assert s["theme"]["color"] == "red" and s["theme"]["font"]["size"] == 12
''',
}, '''
import copy

from tenants.defaults import DEFAULTS
from tenants.settings import settings_for

ORIG = copy.deepcopy(DEFAULTS)


def test_tenants_independent():
    a = settings_for({"theme": {"color": "red"}})
    a["theme"]["font"]["size"] = 30
    a["features"].append("z")
    a["limits"]["users"] = 1
    b = settings_for()
    assert b == ORIG and DEFAULTS == ORIG


def test_overrides_not_aliased():
    ov = {"theme": {"font": {"family": "mono"}}, "features": ["x"], "extra": {"k": [1]}}
    s = settings_for(ov)
    s["theme"]["font"]["family"] = "serif"
    s["features"].append("y")
    s["extra"]["k"].append(2)
    assert ov == {"theme": {"font": {"family": "mono"}}, "features": ["x"], "extra": {"k": [1]}}


def test_lists_replaced_and_deep_merge():
    s = settings_for({"features": ["b"], "theme": {"font": {"size": 14}}})
    assert s["features"] == ["b"] and s["theme"] == {"color": "blue", "font": {"size": 14, "family": "sans"}}
''', {
    "tenants/merge.py": '''
import copy


def deep_merge(base, override):
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out
''',
})


# ---------------------------------------------------------------- 13 env interpolation
task("interpolate", """
`expand(text, env)` in `tmpl/expand.py` replaces `$NAME` and `${NAME}` with values from `env`.
It is wrong in several ways: `\\$HOME` should produce a literal `$HOME`; `${NAME:-default}` should
use `default` when NAME is unset or empty; names are letters, digits and `_`, not starting with a
digit, so `$1` and a lone `$` stay as they are; unset variables without a default become an empty
string; and expansion happens once (a value containing `$X` is not expanded again).
""", {
    "tmpl/__init__.py": "",
    "tmpl/expand.py": '''
import re


def expand(text, env):
    prev = None
    while prev != text:
        prev = text
        text = re.sub(r"\\$\\{?(\\w+)\\}?", lambda m: env.get(m.group(1), m.group(0)), text)
    return text
''',
    "tests/test_basic.py": '''
from tmpl.expand import expand


def test_simple():
    assert expand("hi $USER", {"USER": "ann"}) == "hi ann"
    assert expand("${A}b", {"A": "a"}) == "ab"
''',
}, '''
from tmpl.expand import expand


def test_escape_and_lone_dollar():
    assert expand("cost \\\\$5 and \\\\$HOME", {"HOME": "/h"}) == "cost $5 and $HOME"
    assert expand("a $ b $1", {"1": "x"}) == "a $ b $1"


def test_defaults_and_unset():
    env = {"E": ""}
    assert expand("${X:-dflt}/${E:-e}/$X/${X}", env) == "dflt/e//"
    assert expand("${A:-x y}", {"A": "set"}) == "set"


def test_names_and_single_pass():
    env = {"A_1": "v", "B": "$A_1", "A": "no"}
    assert expand("$A_1-$B-${A}_1", env) == "v-$A_1-no_1"
''', {
    "tmpl/expand.py": '''
import re

_PAT = re.compile(r"\\\\\\$|\\$\\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\\}|\\$([A-Za-z_][A-Za-z0-9_]*)")


def expand(text, env):
    def sub(m):
        if m.group(0) == "\\\\$":
            return "$"
        name = m.group(1) or m.group(3)
        val = env.get(name, "")
        if m.group(1) and m.group(2) is not None and not val:
            return m.group(2)
        return val
    return _PAT.sub(sub, text)
''',
})


# ---------------------------------------------------------------- 14 json path getter
task("jpath", """
`get(data, path)` in `jpath/get.py` fails on several paths. Paths are dot-separated keys with
optional list indexes: `users[0].name`, `a.b[2][1]`. Negative indexes count from the end
(`items[-1]`). A literal dot in a key is written `\\.` (`config.my\\.key`). If any part is
missing (missing key, index out of range, indexing a non-list), return the `default` argument
(None by default) instead of raising. An empty path returns `data` itself.
""", {
    "jpath/__init__.py": "",
    "jpath/get.py": '''
import re


def get(data, path, default=None):
    node = data
    for part in path.split("."):
        m = re.match(r"(\\w+)(?:\\[(\\d+)\\])?$", part)
        if not m:
            return default
        key, idx = m.group(1), m.group(2)
        node = node[key]
        if idx is not None:
            node = node[int(idx)]
    return node
''',
    "tests/test_basic.py": '''
from jpath.get import get


def test_basic():
    d = {"users": [{"name": "ann"}]}
    assert get(d, "users[0].name") == "ann"
''',
}, '''
from jpath.get import get

D = {"users": [{"name": "ann", "tags": ["a", "b"]}, {"name": "bo"}],
     "a": {"b": [[1, 2], [3, 4], [5, 6]]}, "config": {"my.key": 7, "my": {"key": 8}}, "my-key": 9}


def test_multi_and_negative_index():
    assert get(D, "a.b[2][1]") == 6
    assert get(D, "users[-1].name") == "bo"
    assert get(D, "users[0].tags[-2]") == "a"


def test_escaped_dot_and_odd_keys():
    assert get(D, "config.my\\\\.key") == 7
    assert get(D, "config.my.key") == 8
    assert get(D, "my-key") == 9


def test_missing_returns_default():
    assert get(D, "users[5].name") is None
    assert get(D, "users[0].nope", default=0) == 0
    assert get(D, "users.name") is None
    assert get(D, "a.b[0][0][0]", "x") == "x"


def test_empty_path():
    assert get(D, "") is D
''', {
    "jpath/get.py": '''
import re

_PART = re.compile(r"((?:[^.\\[\\\\]|\\\\.)*)((?:\\[-?\\d+\\])*)$")


def _split(path):
    parts, cur, i = [], [], 0
    while i < len(path):
        ch = path[i]
        if ch == "\\\\" and i + 1 < len(path) and path[i + 1] == ".":
            cur.append("\\\\.")
            i += 2
            continue
        if ch == ".":
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
        i += 1
    parts.append("".join(cur))
    return parts


def get(data, path, default=None):
    if path == "":
        return data
    node = data
    for part in _split(path):
        m = _PART.match(part)
        if not m:
            return default
        key = m.group(1).replace("\\\\.", ".")
        idxs = [int(x) for x in re.findall(r"\\[(-?\\d+)\\]", m.group(2))]
        if key:
            if not isinstance(node, dict) or key not in node:
                return default
            node = node[key]
        for i in idxs:
            if not isinstance(node, list) or not -len(node) <= i < len(node):
                return default
            node = node[i]
    return node
''',
})


import tasks_hard  # noqa: E402,F401  round-2 tasks register themselves here
