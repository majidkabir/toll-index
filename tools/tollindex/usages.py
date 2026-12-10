"""The frozen usages of a lane: usages/<basket>/<lane>/<YYYY-MM-DD>.json (methodology § 4)."""
import json
import os
from decimal import Decimal

from .common import BASKET, path


def files(lane):
    d = path("usages", BASKET, lane)
    if not os.path.isdir(d):
        return []
    return sorted(f for f in os.listdir(d) if f.endswith(".json") and len(f) == len("YYYY-MM-DD.json"))


def select_usage(lane, day):
    """The file used on a valuation date: the latest dated on or before it, else the earliest.
    Returns (file name, the frozen export as read, numbers as Decimals)."""
    fs = files(lane)
    if not fs:
        raise SystemExit("lane %s has no frozen usage: run the freeze first" % lane)
    on = [f for f in fs if f[:10] <= day.isoformat()]
    f = on[-1] if on else fs[0]
    with open(path("usages", BASKET, lane, f), encoding="utf-8") as fh:
        return f, json.load(fh, parse_float=Decimal)
