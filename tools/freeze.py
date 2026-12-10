#!/usr/bin/env python3
"""Freezes the basket's routes as ORCT usages (methodology § 4).

  freeze.py --date YYYY-MM-DD [--lanes id,id] [--regimes] [--carbon-cost URL]

--date must be a valuation date (a month's first Tuesday). Each lane is routed once for the route
truck and its usage saved to usages/<basket>/<lane>/<date>.json; an existing file is never
overwritten. --regimes then walks back from the first month of the series to that month and, where
a lane's usage can't be priced on a month's valuation date (a scheme replaced by one with other
objects), derives a new usage from the same stored route on that date.

Needs a carbon-cost server that can reach Sootcase (SOOTCASE_URL, SOOTCASE_API_KEY), and ORCT's
reference calculator (ORCT_DIR) for --regimes.
"""
import argparse
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tollindex.cc import CarbonCost  # noqa: E402
from tollindex.common import (BASE_MONTH, BASKET, FIRST_MONTH, PRICED_KINDS, first_tuesday, lanes, load, month_of,  # noqa: E402
                              months, path)
from tollindex.pricing import Blocked, CheckFailed, Pricer  # noqa: E402
from tollindex.usages import select_usage  # noqa: E402

QUANTITY_KINDS = {"fuel_co2"}


def route_truck():
    b = load(path("basket", BASKET, "trucks.json"))
    return next(t for t in b["trucks"] if t["id"] == b["route_truck"])


def request(lane, day, route=None):
    basket = load(path("basket", BASKET, "lanes.json"))
    t = route_truck()
    req = {"from": lane["from"], "to": lane["to"], "date": day.isoformat(), "time": basket["departure_time"],
           "driver_rest": basket["driver_rest"], "cargo_kg": t["cargo_kg"], "truck": t["truck"], "ferry": "avoid"}
    if route is not None:
        # The stored route decides; carbon-cost refuses ferry with a path.
        req["path"] = route
        del req["ferry"]
    return req


def check_export(lane, ans):
    """Problems with an exported usage for the index (methodology §§ 2-3)."""
    basket = load(path("basket", BASKET, "lanes.json"))
    allowed = set(basket["allowed_countries"])
    p = []
    if not ans.get("complete"):
        p.append("export incomplete: %s" % ans.get("statement", {}).get("issues"))
    events = ans["usage"].get("events") or []
    if len(ans.get("events_meta") or []) != len(events):
        p.append("events_meta doesn't match events")
    for m in ans.get("events_meta") or []:
        if m["kind"] not in PRICED_KINDS:
            p.append("event of kind %s (lanes must have only %s)" % (m["kind"], sorted(PRICED_KINDS)))
        if m["country"] not in allowed:
            p.append("event in %s, outside the basket's countries" % m["country"])
    for m in ans.get("quantities_meta") or []:
        if m["kind"] not in QUANTITY_KINDS:
            p.append("quantity of kind %s" % m["kind"])
    for o in ans.get("outside_usage") or []:
        if "ferry" in o.get("charge", ""):
            p.append("ferry charge on the route: %s" % o)
    countries = {c for c, km in (ans.get("country_km") or {}).items() if km and float(km) > 0}
    if not countries <= allowed:
        p.append("route through %s, outside the basket's countries" % sorted(countries - allowed))
    if countries != set(lane["expected_countries"]):
        p.append("route through %s, the basket expects %s: check the lane" % (sorted(countries),
                                                                               lane["expected_countries"]))
    if not events:
        p.append("no toll events at all")
    return p


def save(lane_id, day, raw):
    p = path("usages", BASKET, lane_id, day.isoformat() + ".json")
    if os.path.exists(p):
        return False
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(raw)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--lanes", default="all")
    ap.add_argument("--regimes", action="store_true")
    ap.add_argument("--carbon-cost", default=os.environ.get("CARBON_COST_URL", "http://localhost:8090"))
    a = ap.parse_args()
    day = date.fromisoformat(a.date)
    if first_tuesday(month_of(day)) != day:
        raise SystemExit("%s is not a valuation date (first Tuesday of its month)" % day)
    chosen = [l for l in lanes() if a.lanes == "all" or l["id"] in a.lanes.split(",")]
    client = CarbonCost(a.carbon_cost)
    failed = []
    for lane in chosen:
        try:
            raw, ans = client.usage(request(lane, day))
        except (RuntimeError, OSError) as e:
            failed.append((lane["id"], ["export on %s: %s" % (day, e)]))
            continue
        problems = check_export(lane, ans)
        if problems:
            failed.append((lane["id"], problems))
            continue
        print("%s: %s" % (lane["id"], "saved" if save(lane["id"], day, raw) else "kept the existing file"))
    if not a.regimes:
        return report(failed)
    bad = {lid for lid, _ in failed}
    gaps = {}  # lane -> [(month, reason)]: months before the base month the data can't price

    def blocked(lane_id, m, reason):
        """A month that can't be priced: a gap before the base month, a failure from it on."""
        if m < BASE_MONTH:
            gaps.setdefault(lane_id, []).append((m, reason))
        else:
            failed.append((lane_id, ["%s: %s" % (m, reason)]))
            bad.add(lane_id)

    pricer = Pricer(client)
    rt = route_truck()
    for m in months(FIRST_MONTH, month_of(day)):
        vd = first_tuesday(m)
        if vd >= day:
            break
        for lane in chosen:
            if lane["id"] in bad:
                continue
            f, frozen = select_usage(lane["id"], vd)
            try:
                pricer.price(frozen, vd, rt["truck"])
                continue
            except Blocked as e:
                why = str(e)
            except (CheckFailed, RuntimeError, OSError) as e:
                failed.append((lane["id"], ["%s: %s: %s" % (m, type(e).__name__, e)]))
                bad.add(lane["id"])
                continue
            try:
                raw, ans = client.usage(request(lane, vd, route=frozen["path"]))
            except (RuntimeError, OSError) as e:
                failed.append((lane["id"], ["%s: %s; deriving a usage: %s" % (m, why, e)]))
                bad.add(lane["id"])
                continue
            problems = check_export(lane, ans)
            if problems:
                blocked(lane["id"], m, "%s; derived usage: %s" % (why, "; ".join(problems)))
                continue
            new = save(lane["id"], vd, raw)
            _, frozen2 = select_usage(lane["id"], vd)
            try:
                pricer.price(frozen2, vd, rt["truck"])
            except (Blocked, CheckFailed, RuntimeError, OSError) as e:
                # Not kept: a later run derives it again once the tariffs allow.
                if new:
                    os.remove(path("usages", BASKET, lane["id"], vd.isoformat() + ".json"))
                if isinstance(e, Blocked):
                    blocked(lane["id"], m, "derived usage still blocked: %s" % e)
                else:
                    failed.append((lane["id"], ["%s: derived usage %s: %s" % (m, type(e).__name__, e)]))
                    bad.add(lane["id"])
                continue
            print("%s: new usage from %s (%s)" % (lane["id"], vd, why))
    for lane_id, ms in sorted(gaps.items()):
        print("::warning::GAP %s: %s to %s (%d months) can't be priced, so they won't be published: %s"
              % (lane_id, ms[0][0], ms[-1][0], len(ms), ms[0][1][:600]))
    return report(failed)


def report(failed):
    """Prints failures as GitHub annotations (a step shows at most 10), the rest plainly."""
    for i, (lid, p) in enumerate(failed):
        text = ("FAILED %s: %s" % (lid, "; ".join(p))).replace("\n", " ")
        print(("::error::" if i < 9 else "") + text[:1500])
    if len(failed) > 9:
        print("::error::%d lanes failed in all; the rest are in the log" % len(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
