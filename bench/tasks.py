"""The lift benchmark: 12 small Python repos, one real bug each.

Each task has
  issue   -- what the agent is told (a bug report, like a GitHub issue)
  files   -- the repo as the agent sees it (buggy module + visible tests that pass)
  hidden  -- the grading test, copied in only after the agent finishes (SWE-bench style)
  fix     -- a reference fix, used only by `python bench/run_lift.py --validate`
             to prove the hidden test fails on the bug and passes on a correct fix

Several bugs have a second edge case the issue mentions but the obvious one-line
patch misses, so an agent that does not verify its fix can fail.
"""

TASKS = {}


def task(name, issue, module, src, visible, hidden, fix):
    TASKS[name] = {
        "issue": issue.strip() + "\n",
        "files": {f"{module}.py": src.lstrip(), "tests/test_basic.py": visible.lstrip()},
        "hidden": hidden.lstrip(),
        "fix": {f"{module}.py": fix.lstrip()},
    }


task("slugify", """
`slugify("Hello, World!")` returns `"hello,-world!"`. It should return `"hello-world"`.
Slugs must contain only lowercase ascii letters, digits and single dashes, with no
leading or trailing dash. Accented letters should become their plain ascii letter
(`"Café Déjà Vu"` -> `"cafe-deja-vu"`).
""", "textkit", '''
def slugify(text):
    """URL slug: lowercase ascii letters, digits, single dashes."""
    return "-".join(text.lower().split())
''', '''
from textkit import slugify

def test_simple():
    assert slugify("hello world") == "hello-world"
''', '''
from textkit import slugify

def test_punctuation():
    assert slugify("Hello, World!") == "hello-world"

def test_accents():
    assert slugify("Café Déjà Vu") == "cafe-deja-vu"

def test_edges():
    assert slugify("  --Rock & Roll--  ") == "rock-roll"
    assert slugify("a   b") == "a-b"
    assert slugify("C3PO / R2D2") == "c3po-r2d2"
''', '''
import re
import unicodedata

def slugify(text):
    """URL slug: lowercase ascii letters, digits, single dashes."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
''')


task("duration", """
`parse_duration("1h30m")` returns 113400 instead of 5400. Durations combine hours,
minutes and seconds in that order, each optional: `"2h"`, `"45s"`, `"1h5s"`,
`"1h30m15s"`. Return the total in seconds. Invalid strings must raise ValueError.
""", "timeparse", '''
import re

_RE = re.compile(r"^(?:(\\d+)h)?(?:(\\d+)m)?$")

def parse_duration(s):
    """'1h30m15s' -> seconds."""
    m = _RE.match(s.strip())
    if not m or not s.strip():
        raise ValueError(s)
    h, mi = (int(x) if x else 0 for x in m.groups())
    return h * 3600 + mi * 3600
''', '''
from timeparse import parse_duration

def test_hours():
    assert parse_duration("2h") == 7200
''', '''
import pytest
from timeparse import parse_duration

def test_issue():
    assert parse_duration("1h30m") == 5400

def test_seconds():
    assert parse_duration("45s") == 45
    assert parse_duration("1h5s") == 3605
    assert parse_duration("1h30m15s") == 5415

def test_invalid():
    for bad in ["", "abc", "5x", "m"]:
        with pytest.raises(ValueError):
            parse_duration(bad)
''', '''
import re

_RE = re.compile(r"^(?:(\\d+)h)?(?:(\\d+)m)?(?:(\\d+)s)?$")

def parse_duration(s):
    """'1h30m15s' -> seconds."""
    m = _RE.match(s.strip())
    if not m or not s.strip():
        raise ValueError(s)
    h, mi, se = (int(x) if x else 0 for x in m.groups())
    return h * 3600 + mi * 60 + se
''')


task("chunks", """
`chunk([1, 2, 3, 4, 5], 2)` returns `[[1, 2], [3, 4]]` and silently drops the 5.
The last chunk may be shorter. `chunk([], 3)` is `[]`, and a size below 1 must
raise ValueError.
""", "listkit", '''
def chunk(items, size):
    """Split items into lists of `size` (the last one may be shorter)."""
    return [items[i:i + size] for i in range(0, len(items) - size + 1, size)]
''', '''
from listkit import chunk

def test_even():
    assert chunk([1, 2, 3, 4], 2) == [[1, 2], [3, 4]]
''', '''
import pytest
from listkit import chunk

def test_issue():
    assert chunk([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]

def test_edges():
    assert chunk([], 3) == []
    assert chunk([1, 2], 5) == [[1, 2]]

def test_bad_size():
    for n in (0, -1):
        with pytest.raises(ValueError):
            chunk([1, 2], n)
''', '''
def chunk(items, size):
    """Split items into lists of `size` (the last one may be shorter)."""
    if size < 1:
        raise ValueError("size must be >= 1")
    return [items[i:i + size] for i in range(0, len(items), size)]
''')


task("intervals", """
`merge([[5, 7], [1, 3], [2, 4]])` returns `[[5, 7], [1, 4]]`; it should be
`[[1, 4], [5, 7]]`. Input can be in any order. Output is sorted, and intervals
that overlap or touch (`[1, 3]` and `[3, 5]`) are merged.
""", "spans", '''
def merge(intervals):
    """Merge overlapping or touching [start, end] intervals; output sorted."""
    out = []
    for s, e in intervals:
        if out and s < out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out
''', '''
from spans import merge

def test_sorted_input():
    assert merge([[1, 3], [2, 4], [6, 8]]) == [[1, 4], [6, 8]]
''', '''
from spans import merge

def test_issue():
    assert merge([[5, 7], [1, 3], [2, 4]]) == [[1, 4], [5, 7]]

def test_touching():
    assert merge([[3, 5], [1, 3]]) == [[1, 5]]

def test_contained_and_empty():
    assert merge([[1, 10], [2, 3], [4, 5]]) == [[1, 10]]
    assert merge([]) == []
''', '''
def merge(intervals):
    """Merge overlapping or touching [start, end] intervals; output sorted."""
    out = []
    for s, e in sorted(intervals):
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out
''')


task("lru", """
Our LRUCache evicts the wrong key. After `c = LRUCache(2); c.put("a", 1); c.put("b", 2);
c.get("a"); c.put("c", 3)`, key "a" is gone but "b" should have been evicted, because
"a" was used more recently. Any access counts as a use: `get` of an existing key and
`put` to an existing key (which also updates its value).
""", "cache", '''
class LRUCache:
    """Least-recently-used cache. get/put on an existing key marks it as used."""

    def __init__(self, capacity):
        self.capacity = capacity
        self.data = {}

    def get(self, key, default=None):
        return self.data.get(key, default)

    def put(self, key, value):
        if key not in self.data and len(self.data) >= self.capacity:
            oldest = next(iter(self.data))
            del self.data[oldest]
        self.data[key] = value
''', '''
from cache import LRUCache

def test_basic():
    c = LRUCache(2)
    c.put("a", 1)
    assert c.get("a") == 1
    assert c.get("zz") is None
''', '''
from cache import LRUCache

def test_get_refreshes():
    c = LRUCache(2); c.put("a", 1); c.put("b", 2); c.get("a"); c.put("c", 3)
    assert c.get("a") == 1 and c.get("b") is None and c.get("c") == 3

def test_put_refreshes_and_updates():
    c = LRUCache(2); c.put("a", 1); c.put("b", 2); c.put("a", 10); c.put("c", 3)
    assert c.get("a") == 10 and c.get("b") is None

def test_capacity_one():
    c = LRUCache(1); c.put("a", 1); c.put("b", 2)
    assert c.get("a") is None and c.get("b") == 2
''', '''
from collections import OrderedDict

class LRUCache:
    """Least-recently-used cache. get/put on an existing key marks it as used."""

    def __init__(self, capacity):
        self.capacity = capacity
        self.data = OrderedDict()

    def get(self, key, default=None):
        if key not in self.data:
            return default
        self.data.move_to_end(key)
        return self.data[key]

    def put(self, key, value):
        if key in self.data:
            self.data.move_to_end(key)
        elif len(self.data) >= self.capacity:
            self.data.popitem(last=False)
        self.data[key] = value
''')


task("roman", """
`roman_to_int("IV")` returns 6 and `roman_to_int("MCMXCIV")` returns 2216. They
should be 4 and 1994. A smaller numeral before a larger one is subtracted.
""", "numerals", '''
VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}

def roman_to_int(s):
    """Roman numeral -> int, with subtractive pairs (IV, IX, XL, XC, CD, CM)."""
    return sum(VALUES[ch] for ch in s.upper())
''', '''
from numerals import roman_to_int

def test_additive():
    assert roman_to_int("III") == 3
    assert roman_to_int("LX") == 60
''', '''
from numerals import roman_to_int

def test_issue():
    assert roman_to_int("IV") == 4
    assert roman_to_int("MCMXCIV") == 1994

def test_more():
    assert roman_to_int("XL") == 40
    assert roman_to_int("CDXLIV") == 444
    assert roman_to_int("ix") == 9
    assert roman_to_int("MMMCMXCIX") == 3999
''', '''
VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}

def roman_to_int(s):
    """Roman numeral -> int, with subtractive pairs (IV, IX, XL, XC, CD, CM)."""
    vals = [VALUES[ch] for ch in s.upper()]
    return sum(-v if i + 1 < len(vals) and v < vals[i + 1] else v for i, v in enumerate(vals))
''')


task("dotted", """
`get(cfg, "db.replica.host", default="none")` raises KeyError when `db` has no
`replica` key. A missing key anywhere along the path must return the default.
Paths can also index lists with a number: `get(cfg, "servers.1.name")`; an
out-of-range index also returns the default.
""", "dotconf", '''
def get(cfg, path, default=None):
    """Read a dotted path from nested dicts/lists, e.g. 'db.host' or 'servers.0.name'."""
    node = cfg
    for part in path.split("."):
        node = node[part]
    return node
''', '''
from dotconf import get

def test_found():
    assert get({"db": {"host": "x"}}, "db.host") == "x"
''', '''
from dotconf import get

CFG = {"db": {"host": "h"}, "servers": [{"name": "a"}, {"name": "b"}], "zero": 0}

def test_issue():
    assert get(CFG, "db.replica.host", default="none") == "none"

def test_lists():
    assert get(CFG, "servers.1.name") == "b"
    assert get(CFG, "servers.5.name", default="?") == "?"

def test_falsy_values_are_found():
    assert get(CFG, "zero", default=9) == 0

def test_through_scalar():
    assert get(CFG, "db.host.port", default=1) == 1
''', '''
def get(cfg, path, default=None):
    """Read a dotted path from nested dicts/lists, e.g. 'db.host' or 'servers.0.name'."""
    node = cfg
    for part in path.split("."):
        if isinstance(node, dict) and part in node:
            node = node[part]
        elif isinstance(node, list) and part.lstrip("-").isdigit() and -len(node) <= int(part) < len(node):
            node = node[int(part)]
        else:
            return default
    return node
''')


task("split_money", """
`split(100, 3)` returns `[33, 33, 33]`, so a cent disappears. Splitting an amount
in cents into n parts must give parts that sum exactly to the amount and differ by
at most 1 cent, larger parts first: `split(100, 3) == [34, 33, 33]`. n must be >= 1.
""", "money", '''
def split(cents, n):
    """Split an amount in cents into n near-equal parts that sum to the amount."""
    return [cents // n] * n
''', '''
from money import split

def test_even():
    assert split(90, 3) == [30, 30, 30]
''', '''
import pytest
from money import split

def test_issue():
    assert split(100, 3) == [34, 33, 33]

def test_sums():
    for total in (0, 1, 7, 101, 99999):
        for n in (1, 2, 3, 7):
            parts = split(total, n)
            assert sum(parts) == total and max(parts) - min(parts) <= 1
            assert parts == sorted(parts, reverse=True)

def test_bad_n():
    with pytest.raises(ValueError):
        split(10, 0)
''', '''
def split(cents, n):
    """Split an amount in cents into n near-equal parts that sum to the amount."""
    if n < 1:
        raise ValueError("n must be >= 1")
    q, r = divmod(cents, n)
    return [q + 1] * r + [q] * (n - r)
''')


task("mean_by", """
`mean_by(rows, "price")` crashes with ValueError when some rows have an empty
string or no "price" key. Missing and empty values should be skipped. If no row
has a value, return None.
""", "stats", '''
def mean_by(rows, column):
    """Mean of a numeric column over csv.DictReader-style rows (values are strings)."""
    vals = [float(r[column]) for r in rows]
    return sum(vals) / len(vals)
''', '''
from stats import mean_by

def test_mean():
    assert mean_by([{"price": "1"}, {"price": "3"}], "price") == 2
''', '''
from stats import mean_by

def test_issue():
    rows = [{"price": "2"}, {"price": ""}, {"name": "x"}, {"price": "4"}]
    assert mean_by(rows, "price") == 3

def test_whitespace_and_none():
    assert mean_by([{"price": " "}, {"price": None}, {"price": "5"}], "price") == 5

def test_nothing():
    assert mean_by([{"price": ""}], "price") is None
    assert mean_by([], "price") is None
''', '''
def mean_by(rows, column):
    """Mean of a numeric column over csv.DictReader-style rows (values are strings)."""
    vals = [float(v) for r in rows if (v := r.get(column)) is not None and str(v).strip()]
    return sum(vals) / len(vals) if vals else None
''')


task("date_range", """
`date_range(date(2024, 1, 1), date(2024, 1, 3))` returns only two dates. The range is
inclusive of both ends. With a step, it must not go past the end:
`date_range(d(1), d(10), step=4)` is days 1, 5 and 9. If start is after end, return [].
""", "calendar_utils", '''
from datetime import timedelta

def date_range(start, end, step=1):
    """Dates from start to end inclusive, every `step` days."""
    days = (end - start).days
    return [start + timedelta(days=i) for i in range(0, days, step)]
''', '''
from datetime import date
from calendar_utils import date_range

def test_same_month_start():
    assert date_range(date(2024, 1, 1), date(2024, 1, 3))[0] == date(2024, 1, 1)
''', '''
from datetime import date
from calendar_utils import date_range

def d(n):
    return date(2024, 1, n)

def test_issue():
    assert date_range(d(1), d(3)) == [d(1), d(2), d(3)]

def test_step():
    assert date_range(d(1), d(10), step=4) == [d(1), d(5), d(9)]
    assert date_range(d(1), d(9), step=4) == [d(1), d(5), d(9)]

def test_single_and_reverse():
    assert date_range(d(2), d(2)) == [d(2)]
    assert date_range(d(3), d(1)) == []
''', '''
from datetime import timedelta

def date_range(start, end, step=1):
    """Dates from start to end inclusive, every `step` days."""
    days = (end - start).days
    return [start + timedelta(days=i) for i in range(0, days + 1, step)]
''')


task("versions", """
`compare("1.10", "1.9")` returns -1, so 1.10 sorts before 1.9. Versions compare
numerically part by part; missing parts count as 0 (`"1.0" == "1"`). A pre-release
suffix sorts before the release: `"1.0.0-rc1" < "1.0.0"`. Return -1, 0 or 1.
""", "semver_lite", '''
def compare(a, b):
    """-1 if a < b, 0 if equal, 1 if a > b. '1.2.3', optional '-pre' suffix."""
    return (a > b) - (a < b)
''', '''
from semver_lite import compare

def test_equal():
    assert compare("1.2.3", "1.2.3") == 0
''', '''
from semver_lite import compare

def test_issue():
    assert compare("1.10", "1.9") == 1
    assert compare("1.9", "1.10") == -1

def test_padding():
    assert compare("1.0", "1") == 0
    assert compare("2", "1.99.99") == 1

def test_prerelease():
    assert compare("1.0.0-rc1", "1.0.0") == -1
    assert compare("1.0.0", "1.0.0-rc1") == 1
    assert compare("1.0.1-rc1", "1.0.0") == 1
''', '''
def _parse(v):
    core, _, pre = v.partition("-")
    nums = [int(x) for x in core.split(".")]
    while nums and nums[-1] == 0:
        nums.pop()
    return nums, pre

def compare(a, b):
    """-1 if a < b, 0 if equal, 1 if a > b. '1.2.3', optional '-pre' suffix."""
    (na, pa), (nb, pb) = _parse(a), _parse(b)
    if na != nb:
        return -1 if na < nb else 1
    if pa == pb:
        return 0
    if not pa:
        return 1
    if not pb:
        return -1
    return -1 if pa < pb else 1
''')


task("wrap", """
`wrap("supercalifragilistic is long", 10)` loops forever. A word longer than the
width goes on its own line, unbroken. Lines never exceed the width otherwise, words
are separated by single spaces, and blank input gives [].
""", "wraptext", '''
def wrap(text, width):
    """Greedy word wrap into lines of at most `width` chars (long words stay whole)."""
    words = text.split()
    lines, line = [], ""
    i = 0
    while i < len(words):
        w = words[i]
        cand = w if not line else line + " " + w
        if len(cand) <= width:
            line = cand
            i += 1
        else:
            lines.append(line)
            line = ""
    if line:
        lines.append(line)
    return lines
''', '''
from wraptext import wrap

def test_simple():
    assert wrap("the quick brown fox", 10) == ["the quick", "brown fox"]
''', '''
from wraptext import wrap

def test_issue():
    assert wrap("supercalifragilistic is long", 10) == ["supercalifragilistic", "is long"]

def test_long_word_mid_line():
    assert wrap("a bbbbbbbbbbbb c", 5) == ["a", "bbbbbbbbbbbb", "c"]

def test_blank_and_spaces():
    assert wrap("   ", 4) == []
    assert wrap("a   b", 10) == ["a b"]
''', '''
def wrap(text, width):
    """Greedy word wrap into lines of at most `width` chars (long words stay whole)."""
    lines, line = [], ""
    for w in text.split():
        cand = w if not line else line + " " + w
        if len(cand) <= width or not line:
            line = cand
        else:
            lines.append(line)
            line = w
    if line:
        lines.append(line)
    return lines
''')
