"""Shared helpers: paths, dates, decimals, JSON."""
import hashlib
import json
import os
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal

# TOLL_INDEX_ROOT lets the tests run the tools on a copy.
ROOT = os.path.abspath(os.environ.get("TOLL_INDEX_ROOT") or os.path.join(os.path.dirname(__file__), "..", ".."))
BASKET = "v1"
BASE_MONTH = "2026-01"
FIRST_MONTH = "2024-01"
CORRECTION_DAYS = 10
CENT = Decimal("0.01")
# Kinds of usage events the index prices (methodology section 2).
PRICED_KINDS = {"road_toll", "area_charge"}


def path(*parts):
    return os.path.join(ROOT, *parts)


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def dump(obj, p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    os.replace(tmp, p)


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def dec(s):
    """A decimal from a string or int, never from a float."""
    if isinstance(s, float):
        raise TypeError("float given where a decimal string is needed: %r" % s)
    return Decimal(str(s))


def cents(d):
    return d.quantize(CENT, rounding=ROUND_HALF_EVEN)


def fmt(d):
    """A decimal as a plain string with two decimals."""
    return format(cents(d), "f")


def first_tuesday(month):
    """The valuation date of a month 'YYYY-MM' (methodology section 5)."""
    y, m = (int(x) for x in month.split("-"))
    d = date(y, m, 1)
    return d + timedelta(days=(1 - d.weekday()) % 7)


def months(first, last):
    """Months from first to last, both 'YYYY-MM', inclusive."""
    y, m = (int(x) for x in first.split("-"))
    ly, lm = (int(x) for x in last.split("-"))
    out = []
    while (y, m) <= (ly, lm):
        out.append("%04d-%02d" % (y, m))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def month_of(d):
    return "%04d-%02d" % (d.year, d.month)


def add_months(month, n):
    y, m = (int(x) for x in month.split("-"))
    k = y * 12 + (m - 1) + n
    return "%04d-%02d" % (k // 12, k % 12 + 1)


def last_valued_month(today):
    """The newest month whose valuation date is before today (published the day after)."""
    m = month_of(today)
    if first_tuesday(m) < today:
        return m
    return add_months(m, -1)


def final_from(published):
    return published + timedelta(days=CORRECTION_DAYS)


def lanes():
    return load(path("basket", BASKET, "lanes.json"))["lanes"]


def trucks():
    return load(path("basket", BASKET, "trucks.json"))["trucks"]


def lane_ids():
    return [l["id"] for l in lanes()]


def truck_ids():
    return [t["id"] for t in trucks()]

