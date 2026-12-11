#!/usr/bin/env python3
"""series/forward.csv: announced tariffs priced on their start dates (methodology § 8).

Not index values: the file is rewritten on every run. For each lane, every dataset of a scheme its
current usage uses that starts after today and within a year is priced on its first day.

A future day has no ECB rate yet, so carbon-cost can't price it (it never guesses a rate). So each
row is priced by carbon-cost on the latest valuation date (which also maps the truck to ORCT's
vehicle), and that usage is then moved to the start date and priced by ORCT's reference calculator
with the datasets in force then. Amounts are in each charge's currency; the EUR columns use the ECB
rates of the latest valuation date (`rates_of`).
"""
import argparse
import os
import sys
from datetime import date, timedelta
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tollindex import series  # noqa: E402
from tollindex.cc import CarbonCost  # noqa: E402
from tollindex.common import cents, dec, first_tuesday, fmt, lanes, last_valued_month, path, trucks  # noqa: E402
from tollindex.pricing import Blocked, CheckFailed, Pricer, priced_usage  # noqa: E402
from tollindex.redate import redate  # noqa: E402
from tollindex.usages import select_usage  # noqa: E402

COLUMNS = ["date", "lane", "truck", "amounts", "eur_total", "eur_co2", "rates_of", "new_datasets", "note"]
CO2 = {"co2", "carbon_price"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--today", default=date.today().isoformat())
    ap.add_argument("--carbon-cost", default=os.environ.get("CARBON_COST_URL", "http://localhost:8090"))
    a = ap.parse_args()
    today = date.fromisoformat(a.today)
    pricer = Pricer(CarbonCost(a.carbon_cost))
    feed = pricer.feed
    now = first_tuesday(last_valued_month(today))
    rows = []
    for lane in lanes():
        _, frozen = select_usage(lane["id"], today)
        # Only the schemes the index prices (methodology § 2), not fuel taxes.
        schemes = {feed.by_id[e["dataset"]]["scheme"] for e in priced_usage(frozen)["events"]
                   if e["dataset"] in feed.by_id}
        starts = {}
        for e in feed.entries:
            vf = date.fromisoformat(e["valid_from"])
            if e["scheme"] in schemes and today < vf <= today + timedelta(days=365):
                starts.setdefault(vf, []).append(e["id"])
        if not starts:
            continue
        for t in trucks():
            base = {"lane": lane["id"], "truck": t["id"], "rates_of": now.isoformat()}
            try:
                _, ans, am = pricer.price(frozen, now, t["truck"])
            except (Blocked, CheckFailed) as e:
                for day, ids in sorted(starts.items()):
                    rows.append(dict(base, date=day.isoformat(), amounts="", eur_total="", eur_co2="",
                                     new_datasets=";".join(sorted(ids)), note="not priced: %s" % e))
                continue
            rates = am["rates"]
            for day, ids in sorted(starts.items()):
                row = dict(base, date=day.isoformat(), new_datasets=";".join(sorted(ids)))
                usage, issues = redate(ans["usage"], day, feed)
                if issues:
                    rows.append(dict(row, amounts="", eur_total="", eur_co2="",
                                     note="not priced: " + "; ".join(i["message"] for i in issues)))
                    continue
                docs = [feed.doc(i) for i in sorted({e["dataset"] for e in usage["events"]})]
                st = pricer.orct.calculate(docs, usage)
                if not st["complete"]:
                    rows.append(dict(row, amounts="", eur_total="", eur_co2="",
                                     note="not priced: " + "; ".join(i["message"] for i in st["issues"])))
                    continue
                totals = {x["currency"]: dec(x["amount"]) for x in st["totals"]}
                missing = sorted(set(totals) - set(rates))
                eur = co2 = Decimal(0)
                if not missing:
                    eur = sum((cents(v / rates[c]) for c, v in totals.items()), Decimal(0))
                    co2 = cents(sum((dec(l["amount"]) / rates[l["currency"]] for l in st["lines"]
                                     if l["component"] in CO2), Decimal(0)))
                rows.append(dict(row, amounts="; ".join("%s %s" % (c, totals[c]) for c in sorted(totals)),
                                 eur_total="" if missing else fmt(eur), eur_co2="" if missing else fmt(co2),
                                 note=("no rate for %s" % ", ".join(missing)) if missing else ""))
    os.makedirs(path("series"), exist_ok=True)
    with open(path("series", "forward.csv"), "w", encoding="utf-8") as f:
        f.write(series.write(rows, COLUMNS))
    print("forward: %d rows" % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
