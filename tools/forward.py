#!/usr/bin/env python3
"""series/forward.csv: announced tariffs priced on their start dates (methodology § 8).

Not index values: the file is rewritten on every run. For each lane, every dataset of a scheme its
current usage uses that starts after today and within a year is priced on its first day.
"""
import argparse
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tollindex import series  # noqa: E402
from tollindex.cc import CarbonCost  # noqa: E402
from tollindex.common import fmt, lanes, path, trucks  # noqa: E402
from tollindex.pricing import Blocked, Pricer  # noqa: E402
from tollindex.usages import select_usage  # noqa: E402

COLUMNS = ["date", "lane", "truck", "eur_total", "eur_co2", "new_datasets", "note"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--today", default=date.today().isoformat())
    ap.add_argument("--carbon-cost", default=os.environ.get("CARBON_COST_URL", "http://localhost:8090"))
    a = ap.parse_args()
    today = date.fromisoformat(a.today)
    pricer = Pricer(CarbonCost(a.carbon_cost))
    by_id = pricer.feed.by_id
    rows = []
    for lane in lanes():
        _, frozen = select_usage(lane["id"], today)
        schemes = {by_id[d["id"]]["scheme"] for d in frozen["datasets"] if d["id"] in by_id}
        starts = {}
        for e in pricer.feed.entries:
            vf = date.fromisoformat(e["valid_from"])
            if e["scheme"] in schemes and today < vf <= today + timedelta(days=365):
                starts.setdefault(vf, []).append(e["id"])
        for day, ids in sorted(starts.items()):
            for t in trucks():
                try:
                    _, _, am = pricer.price(frozen, day, t["truck"])
                    rows.append({"date": day.isoformat(), "lane": lane["id"], "truck": t["id"],
                                 "eur_total": fmt(am["eur_total"]), "eur_co2": fmt(am["components"]["co2"]),
                                 "new_datasets": ";".join(sorted(ids)), "note": ""})
                except Blocked as e:
                    rows.append({"date": day.isoformat(), "lane": lane["id"], "truck": t["id"], "eur_total": "",
                                 "eur_co2": "", "new_datasets": ";".join(sorted(ids)), "note": "not priced: %s" % e})
    os.makedirs(path("series"), exist_ok=True)
    with open(path("series", "forward.csv"), "w", encoding="utf-8") as f:
        f.write(series.write(rows, COLUMNS))
    print("forward: %d rows" % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
