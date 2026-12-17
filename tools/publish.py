#!/usr/bin/env python3
"""Prices the months due and appends them to series/ (methodology §§ 5-9).

  publish.py [--today YYYY-MM-DD] [--carbon-cost URL]
  publish.py --correct YYYY-MM|all [--today ...]

Needs a carbon-cost server (pins.json's release) and ORCT's reference calculator (ORCT_DIR).
Writes nothing when any check fails. Prints what it published; exit 0 also when nothing was due.
"""
import argparse
import csv
import io
import json
import os
import sys
from datetime import date
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tollindex import series  # noqa: E402
from tollindex.cc import CarbonCost  # noqa: E402
from tollindex.common import (BASE_MONTH, BASKET, FIRST_MONTH, add_months, dec, dump, final_from,  # noqa: E402
                              first_tuesday, lanes, last_valued_month, load, months, path, trucks)
from tollindex.pricing import COMPONENTS, Blocked, Pricer, eur_at  # noqa: E402
from tollindex.usages import select_usage  # noqa: E402

INDEX = path("series", "index.csv")
BY_COUNTRY = path("series", "by_country.csv")


def read_text(p):
    return open(p, encoding="utf-8").read() if os.path.exists(p) else ""


def write_text(p, s):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)


def due_months(rows, today):
    """Months to price (methodology § 8)."""
    last = last_valued_month(today)
    if last < BASE_MONTH:
        return []
    if not rows:
        return months(FIRST_MONTH, last)
    have = {r["month"] for r in rows}
    newest = max(have)
    out = [m for m in months(add_months(newest, 1), last)] if newest < last else []
    # The newest month again while incomplete, until the next valuation date.
    want = len(lanes() + [None]) * len(trucks())
    if sum(1 for r in rows if r["month"] == newest and not r["correction_of"]) < want \
            and today <= first_tuesday(add_months(newest, 1)):
        out.insert(0, newest)
    return out


class Run:
    def __init__(self, client, today, carbon_cost):
        self.pricer = Pricer(client)
        self.today = today
        self.carbon_cost = carbon_cost
        self.priced = {}   # (month, lane, truck) -> (raw, ans, amounts, usage file)
        self.blocked = {}  # (month, lane, truck) -> reason

    def price_month(self, month):
        day = first_tuesday(month)
        for lane in lanes():
            usage_file, frozen = select_usage(lane["id"], day)
            for t in trucks():
                k = (month, lane["id"], t["id"])
                try:
                    raw, ans, am = self.pricer.price(frozen, day, t["truck"])
                    self.priced[k] = (raw, ans, am, usage_file)
                except Blocked as e:
                    self.blocked[k] = str(e)


def base_values(rows, run):
    """(eur_total, eur_co2) per (lane, truck) of the base month, plus its EUR rates."""
    latest = series.latest(rows)
    base, rates = {}, {}
    for lane in [l["id"] for l in lanes()] + ["BASKET"]:
        for t in [t["id"] for t in trucks()]:
            r = latest.get((BASKET, BASE_MONTH, lane, t))
            if r is not None:
                base[(lane, t)] = (dec(r["eur_total"]), dec(r["eur_co2"]))
            elif (BASE_MONTH, lane, t) in run.priced:
                am = run.priced[(BASE_MONTH, lane, t)][2]
                base[(lane, t)] = (am["eur_total"], am["components"]["co2"])
    fx_file = path("evidence", BASE_MONTH, "base_fx.json")
    if os.path.exists(fx_file):
        rates = {c: dec(v) for c, v in load(fx_file)["per_eur"].items()}
    else:
        for (m, _, _), (_, _, am, _) in run.priced.items():
            if m != BASE_MONTH:
                continue
            for c, r in am["rates"].items():
                if rates.setdefault(c, r) != r:
                    raise SystemExit("base month has two EUR rates for %s" % c)
    return base, rates


def rows_for(month, run, base, rates, published, correction_of=None):
    """Rows of a month: every priced lane x truck, and BASKET per truck when every lane is priced."""
    out, by_country = [], []
    day = first_tuesday(month)
    for t in [t["id"] for t in trucks()]:
        basket_am, basket_fx, basket_ds, complete = None, Decimal(0), set(), True
        for lane in [l["id"] for l in lanes()]:
            k = (month, lane, t)
            if k not in run.priced:
                complete = False
                continue
            raw, ans, am, _ = run.priced[k]
            if (lane, t) not in base:
                raise SystemExit("no base-month value for %s / %s" % (lane, t))
            fx = eur_at(am["totals"], rates)
            ds = {d["sha256"] for d in ans["datasets"]}
            out.append(series.make_row(BASKET, month, day, lane, t, am, fx, base[(lane, t)], published,
                                       final_from(published), run.carbon_cost, ds, correction_of or ""))
            for (country, cur), (a, e) in sorted(am["by_country"].items()):
                by_country.append({"basket": BASKET, "month": month, "lane": lane, "truck": t, "country": country,
                                   "currency": cur, "amount": format(a, "f"), "eur": format(e, "f"),
                                   "published": published.isoformat(), "correction_of": correction_of or ""})
            if basket_am is None:
                basket_am = {"eur_total": Decimal(0), "components": {c: Decimal(0) for c in COMPONENTS},
                             "rounding": Decimal(0)}
            basket_am["eur_total"] += am["eur_total"]
            basket_am["rounding"] += am["rounding"]
            for c in COMPONENTS:
                basket_am["components"][c] += am["components"][c]
            basket_fx += fx
            basket_ds |= ds
        if complete and basket_am is not None:
            if ("BASKET", t) not in base:
                raise SystemExit("no base-month BASKET value for %s" % t)
            out.append(series.make_row(BASKET, month, day, "BASKET", t, basket_am, basket_fx, base[("BASKET", t)],
                                       published, final_from(published), run.carbon_cost, basket_ds,
                                       correction_of or ""))
    return out, by_country


def add_basket_base(base):
    for t in [t["id"] for t in trucks()]:
        if ("BASKET", t) in base:
            continue
        parts = [base.get((l["id"], t)) for l in lanes()]
        if all(p is not None for p in parts):
            base[("BASKET", t)] = (sum(p[0] for p in parts), sum(p[1] for p in parts))


def save_evidence(run, month, keys=()):
    """Writes the priced answers of a month's new rows (keys: (lane, truck)) and every dataset used."""
    for (m, lane, t), (raw, _, _, usage_file) in run.priced.items():
        if month is None or m != month or (lane, t) not in keys:
            continue
        p = path("evidence", month, lane, t + ".json")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(raw)
    for sha, b in run.pricer.datasets.items():
        p = path("evidence", "datasets", sha + ".orct.json")
        if not os.path.exists(p):
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(b)


def describe_dataset(run, dataset_id):
    """One line on a new tariff dataset: its scheme, start, legal basis and first source, from the
    dataset itself, so a reader sees what changed without opening it."""
    try:
        doc = run.pricer.feed.doc(dataset_id)
    except Exception:  # an older dataset no longer in the feed: the id says enough
        return "`%s`" % dataset_id
    ds = doc["dataset"]
    text = "`%s`: %s, from %s" % (dataset_id, ds["scheme"].get("name") or ds["scheme"]["id"], ds["valid_from"])
    method = " ".join((ds.get("method") or "").split())
    if method:
        text += ". " + (method if len(method) <= 300 else method[:297].rsplit(" ", 1)[0] + " …")
    src = (doc.get("sources") or [{}])[0]
    if src.get("url"):
        text += " Source: [%s](%s)" % (src.get("title") or src["url"], src["url"])
    return text


def changes_entry(month, run, prev_ds, rows):
    day = first_tuesday(month)
    lines = ["## %s (valuation date %s)" % (month, day.isoformat()), ""]
    now = set()
    for (m, _, _), (_, ans, _, _) in run.priced.items():
        if m == month:
            now |= {d["id"] for d in ans["datasets"]}
    new = sorted(now - prev_ds)
    if new and prev_ds:
        lines.append("- Tariffs new since the month before: " + ", ".join("`%s`" % d for d in new) + ".")
        for d in new:
            lines.append("  - " + describe_dataset(run, d))
    elif not prev_ds:
        lines.append("- First month of the series.")
    else:
        lines.append("- No tariff changed since the month before.")
    blocked = sorted((k, v) for k, v in run.blocked.items() if k[0] == month)
    for (m, lane, t), why in blocked:
        lines.append("- Not published yet: %s, %s: %s" % (lane, t, why))
    if not rows:
        lines.append("- Nothing published.")
    return "\n".join(lines) + "\n", now


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--today", default=date.today().isoformat())
    ap.add_argument("--carbon-cost", default=os.environ.get("CARBON_COST_URL", "http://localhost:8090"))
    ap.add_argument("--correct", metavar="YYYY-MM|all",
                    help="re-price one published month, or every month still inside its correction window")
    a = ap.parse_args()
    today = date.fromisoformat(a.today)
    pins = load(path("pins.json"))
    if not pins.get("carbon_cost"):
        print("pins.json has no carbon-cost release yet: nothing to do")
        return 0
    client = CarbonCost(a.carbon_cost)
    run = Run(client, today, pins["carbon_cost"])
    rows = series.read(read_text(INDEX))
    if a.correct:
        return correct(a.correct, run, rows, today)

    todo = due_months(rows, today)
    if not todo:
        print("nothing due")
        return 0
    launch = not rows
    if launch and BASE_MONTH not in todo:
        raise SystemExit("launch must include the base month")
    for m in ([BASE_MONTH] if launch else []) + [m for m in todo if not (launch and m == BASE_MONTH)]:
        run.price_month(m)
    base, rates = base_values(rows, run)
    if launch:
        missing = [k for k in run.blocked if k[0] == BASE_MONTH]
        if missing:
            raise SystemExit("base month incomplete, can't launch: %s" % missing)
        dump({"month": BASE_MONTH, "per_eur": {c: format(r, "f") for c, r in sorted(rates.items())}},
             path("evidence", BASE_MONTH, "base_fx.json"))
    add_basket_base(base)

    have = {series.key(r) for r in rows}
    new_rows, new_country = [], []
    changes = []
    prev_ds = set()
    if rows:
        newest = max(r["month"] for r in rows)
        prev_ds = latest_datasets(newest)
    for m in todo:
        mrows, mc = rows_for(m, run, base, rates, today)
        mrows = [r for r in mrows if series.key(r) not in have]
        keys = {(r["lane"], r["truck"]) for r in mrows}
        mc = [c for c in mc if (c["lane"], c["truck"]) in keys]
        if not mrows:
            continue
        save_evidence(run, m, keys)
        new_rows += mrows
        new_country += mc
        if any(r["month"] == m for r in rows):
            added = sorted("%s, %s" % (r["lane"], r["truck"]) for r in mrows)
            changes.append("## %s: added on %s\n\n%s\n" % (m, today.isoformat(),
                                                           "\n".join("- Published now: %s." % x for x in added)))
        else:
            text, prev_ds = changes_entry(m, run, prev_ds, mrows)
            changes.append(text)
    if not new_rows:
        print("nothing new could be published")
        for k, v in sorted(run.blocked.items()):
            print("blocked %s: %s" % ("/".join(k), v))
        return 0
    all_rows = rows + new_rows
    problems = series.append_only(rows, all_rows)
    if problems:
        raise SystemExit("append-only check failed: %s" % problems)
    write_text(INDEX, series.write(all_rows))
    write_text(BY_COUNTRY, series.write(read_rows(BY_COUNTRY) + new_country, series.BY_COUNTRY))
    if launch:
        changes.insert(0, "## Launch (%s)\n\n- Months %s to %s calculated at launch with the rules of basket v1.\n"
                       % (today.isoformat(), FIRST_MONTH, todo[-1]))
    old = read_text(path("changes.md"))
    head = "# Changes\n\nNewest first. Generated by tools/publish.py; notes by hand are kept.\n\n"
    body = old[len(head):] if old.startswith(head) else old
    write_text(path("changes.md"), head + "\n".join(reversed(changes)) + ("\n" + body if body else ""))
    published = sorted({r["month"] for r in new_rows})
    print("published: " + ", ".join(published))
    write_tag(published[-1])
    return 0


def read_rows(p):
    t = read_text(p)
    return list(csv.DictReader(io.StringIO(t))) if t.strip() else []


def latest_datasets(month):
    """Dataset ids used in a month, from its evidence."""
    out = set()
    d = path("evidence", month)
    for root, _, files in os.walk(d):
        for f in files:
            if f.endswith(".json") and f != "base_fx.json":
                ans = json.load(open(os.path.join(root, f), encoding="utf-8"))
                out |= {x["id"] for x in ans.get("datasets", [])}
    return out


def correct(which, run, rows, today):
    """Re-prices published months and appends correction rows where values differ, only inside the
    correction window (methodology § 8). which: one month (YYYY-MM), or "all": every published
    month whose values aren't final yet. A corrected base month changes the index of every month
    of its lanes, so with "all" those months are corrected too. Each month's corrections carry that
    month's tag sequence (YYYY-MM, YYYY-MM.1, ...) in correction_of and keep their evidence under
    evidence/corrections/<month>.<n>; the release is tagged with the newest month's."""
    latest = series.latest(rows)
    published = sorted({k[1] for k in latest})
    if which == "all":
        todo = [m for m in published
                if all(today < date.fromisoformat(r["final_from"]) for k, r in latest.items() if k[1] == m)]
        if not todo:
            raise SystemExit("no published month is inside its correction window")
    else:
        todo = [which]
    for month in todo:
        mine = [r for k, r in latest.items() if k[1] == month]
        if not mine:
            raise SystemExit("%s is not published" % month)
        if any(today >= date.fromisoformat(r["final_from"]) for r in mine):
            raise SystemExit("%s is final: document the error in changes.md, the values stay" % month)
    if which == BASE_MONTH:
        raise SystemExit("%s is the base month: it sets every month's index, so correct with --correct all" % BASE_MONTH)
    if BASE_MONTH in todo and set(published) - set(todo):
        raise SystemExit("the base month can be corrected only with every month after it: %s are final"
                         % ", ".join(sorted(set(published) - set(todo))))
    for month in sorted(set(todo) | {BASE_MONTH}):
        run.price_month(month)
    base, rates = base_values(rows, run)
    if BASE_MONTH in todo:
        # The corrected base month's values are what every month's index uses.
        base = {}
        for lane in [l["id"] for l in lanes()]:
            for t in [tr["id"] for tr in trucks()]:
                k = (BASE_MONTH, lane, t)
                if k in run.priced:
                    am = run.priced[k][2]
                    base[(lane, t)] = (am["eur_total"], am["components"]["co2"])
    add_basket_base(base)
    compare = [c for c in series.COLUMNS if c.startswith(("eur_", "index_"))]
    all_rows, new_country, tags = list(rows), [], []
    for month in todo:
        mine = {k: r for k, r in latest.items() if k[1] == month}
        prev = [r["correction_of"] for r in rows if r["month"] == month and r["correction_of"]]
        n = len(set(prev)) + 1
        prev_tag = month if n == 1 else "%s.%d" % (month, n - 1)
        fresh, fresh_c = rows_for(month, run, base, rates, today, correction_of=prev_tag)
        changed = [r for r in fresh if (r["basket"], r["month"], r["lane"], r["truck"]) in mine
                   and any(r[c] != mine[(r["basket"], r["month"], r["lane"], r["truck"])][c] for c in compare)]
        if not changed:
            continue
        for r in changed:
            r["final_from"] = mine[(r["basket"], r["month"], r["lane"], r["truck"])]["final_from"]
        all_rows += changed
        keys = {(r["lane"], r["truck"]) for r in changed}
        new_country += [c for c in fresh_c if (c["lane"], c["truck"]) in keys]
        tag = "%s.%d" % (month, n)
        p = path("evidence", "corrections", tag)
        for (m, lane, t), (raw, _, _, _) in run.priced.items():
            if m == month and (lane, t) in keys:
                os.makedirs(os.path.join(p, lane), exist_ok=True)
                with open(os.path.join(p, lane, t + ".json"), "wb") as f:
                    f.write(raw)
        tags.append(tag)
        print("corrected: %s (%d rows), tag %s" % (month, len(changed), tag))
    if not tags:
        print("no difference: nothing to correct")
        return 0
    problems = series.append_only(rows, all_rows)
    if problems:
        raise SystemExit("append-only check failed: %s" % problems)
    write_text(INDEX, series.write(all_rows))
    write_text(BY_COUNTRY, series.write(read_rows(BY_COUNTRY) + new_country, series.BY_COUNTRY))
    save_evidence(run, None)
    write_tag(max(tags))
    return 0


def write_tag(tag):
    """The release tag for the workflow, in .release-tag (not committed)."""
    write_text(path(".release-tag"), tag + "\n")


if __name__ == "__main__":
    sys.exit(main())
