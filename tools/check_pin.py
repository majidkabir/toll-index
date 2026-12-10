#!/usr/bin/env python3
"""A new carbon-cost release must reproduce the last three published months exactly
(methodology § 9, check 6). Run by CI when pins.json changes.

  check_pin.py [--carbon-cost URL]
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tollindex import series  # noqa: E402
from tollindex.cc import CarbonCost  # noqa: E402
from tollindex.common import BASKET, fmt, first_tuesday, lanes, path, trucks  # noqa: E402
from tollindex.pricing import Blocked, Pricer  # noqa: E402
from tollindex.usages import select_usage  # noqa: E402

PARTS = {"eur_infrastructure": "infrastructure", "eur_air": "air", "eur_noise": "noise",
         "eur_air_noise": "air_noise", "eur_co2": "co2", "eur_toll": "toll"}
# eur_rounding follows from the total and the parts.


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--carbon-cost", default=os.environ.get("CARBON_COST_URL", "http://localhost:8090"))
    a = ap.parse_args()
    p = path("series", "index.csv")
    rows = series.read(open(p, encoding="utf-8").read()) if os.path.exists(p) else []
    if not rows:
        print("nothing published yet")
        return 0
    latest = series.latest(rows)
    recent = sorted({r["month"] for r in rows})[-3:]
    pricer = Pricer(CarbonCost(a.carbon_cost))
    problems = []
    for m in recent:
        day = first_tuesday(m)
        for lane in lanes():
            _, frozen = select_usage(lane["id"], day)
            for t in trucks():
                r = latest.get((BASKET, m, lane["id"], t["id"]))
                if r is None:
                    continue
                try:
                    _, _, am = pricer.price(frozen, day, t["truck"])
                except Blocked as e:
                    problems.append("%s %s %s: now blocked: %s" % (m, lane["id"], t["id"], e))
                    continue
                if fmt(am["eur_total"]) != r["eur_total"]:
                    problems.append("%s %s %s: eur_total %s, published %s" % (m, lane["id"], t["id"],
                                                                             fmt(am["eur_total"]), r["eur_total"]))
                for col, comp in PARTS.items():
                    if fmt(am["components"][comp]) != r[col]:
                        problems.append("%s %s %s: %s %s, published %s" % (m, lane["id"], t["id"], col,
                                                                          fmt(am["components"][comp]), r[col]))
    for x in problems:
        print("PROBLEM: " + x)
    print("months %s: %d problems" % (", ".join(recent), len(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
