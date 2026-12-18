#!/usr/bin/env python3
"""Recomputes a published release without carbon-cost and without the network (methodology § 9).

  verify.py [--month YYYY-MM] [--all]

Run it in an unpacked release (or set TOLL_INDEX_ROOT to one), with ORCT_DIR pointing to a checkout
of majidkabir/orct at the commit named in release.json (`orct`). For every published lane row
(newest month only, unless --month or --all) it checks, from the release's own files:

1. every dataset file in evidence/datasets/ matches its SHA-256 (each row is checked on the files
   its datasets column names);
2. the priced usage is the lane's frozen usage (usages/v1) moved to the valuation date: same
   objects, same km, same local time of day, the first event on the valuation date, and each
   event's dataset in force on its local date;
3. ORCT's reference calculator prices that usage with those dataset files to the same totals;
4. the row's EUR amounts follow from those totals and the ECB rates stored with the evidence;
5. tools/check.py's sums, index formulas and BASKET totals (run it too: `python3 tools/check.py`).

Prints one line per problem and exits 1 if there is any.
"""
import argparse
import json
import os
import sys
from datetime import date
from decimal import Decimal
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tollindex import series  # noqa: E402
from tollindex.common import BASKET, dec, path, sha256_bytes  # noqa: E402
from tollindex.pricing import COMPONENTS, CheckFailed, amounts, orct_module, priced_usage  # noqa: E402
from tollindex.redate import Feed, parse_time, redate, same_events  # noqa: E402
from tollindex.usages import select_usage  # noqa: E402

PARTS = {"eur_" + c: c for c in COMPONENTS}


def stored_datasets():
    """Every dataset file stored with the evidence: its feed entry and its document, by SHA-256.
    A dataset id can be stored more than once (a corrected file keeps its id), so rows go by hash."""
    d = path("evidence", "datasets")
    entries, docs, problems = [], {}, []
    for n in sorted(os.listdir(d)):
        if not n.endswith(".orct.json"):
            continue
        b = open(os.path.join(d, n), "rb").read()
        sha = n[:-len(".orct.json")]
        if sha256_bytes(b) != sha:
            problems.append("evidence/datasets/%s doesn't match its SHA-256" % n)
            continue
        doc = json.loads(b, parse_float=Decimal)
        ds = doc["dataset"]
        entries.append({"id": ds["id"], "scheme": ds["scheme"]["id"], "valid_from": ds["valid_from"],
                        "valid_to": ds.get("valid_to"), "file": n, "sha256": sha})
        docs[sha] = doc
    return entries, docs, problems


def row_feed(r, entries, docs):
    """The feed and the documents by id, one file per dataset id: where a row's datasets column names
    a file, that one, so a correction and the row it corrects are each checked on their own files."""
    shas = set(r["datasets"].split(";"))
    by_id = {}
    for e in entries:  # one file per dataset id: the row's own where it names one
        if e["id"] not in by_id or e["sha256"] in shas:
            by_id[e["id"]] = e
    mine = list(by_id.values())
    by_file = {e["file"]: docs[e["sha256"]] for e in mine}
    return Feed({"datasets": mine}, lambda f, h: by_file[f]), {e["id"]: docs[e["sha256"]] for e in mine}


def in_force(doc, day):
    ds = doc["dataset"]
    return ds["valid_from"] <= day and (ds.get("valid_to") in (None, "") or day <= ds["valid_to"])


def check_row(r, ev_path, feed, docs, orct):
    out = []
    key = "%s %s %s" % (r["month"], r["lane"], r["truck"])
    ans = json.load(open(ev_path, encoding="utf-8"), parse_float=Decimal)
    day = date.fromisoformat(r["valuation_date"])
    if ans.get("date") != day.isoformat():
        out.append("%s: evidence is for %s" % (key, ans.get("date")))

    # 2. The frozen usage, moved to the valuation date.
    _, frozen = select_usage(r["lane"], day)
    mine, issues = redate(priced_usage(frozen), day, feed)
    used = ans["usage"]
    if issues:
        out.append("%s: re-dating from the stored datasets: %s" % (key, issues))
    else:
        diff = same_events(mine, used)
        if diff:
            out.append("%s: priced usage isn't the frozen usage on %s: %s" % (key, day, diff))
    for e in used["events"]:
        doc = docs.get(e["dataset"])
        if doc is None:
            out.append("%s: dataset %s not stored" % (key, e["dataset"]))
            continue
        local = parse_time(e["time"]).astimezone(ZoneInfo(doc["dataset"]["timezone"]))
        if not in_force(doc, local.date().isoformat()):
            out.append("%s: %s isn't in force on %s" % (key, e["dataset"], local.date()))
    named = {d["id"] for d in ans["datasets"]}
    if named != {e["dataset"] for e in used["events"]}:
        out.append("%s: datasets listed don't match the usage's" % key)
    for d in ans["datasets"]:
        if d["sha256"] not in r["datasets"].split(";"):
            out.append("%s: dataset %s not named in the row" % (key, d["sha256"][:12]))

    # 3. ORCT's reference calculator on the stored files.
    try:
        ref = orct.calculate([docs[i] for i in sorted(named) if i in docs], used)
    except Exception as e:  # a reference calculator failure is a finding, not a crash
        out.append("%s: reference calculator failed: %s" % (key, e))
        return out
    if not ref["complete"]:
        out.append("%s: reference calculator: incomplete: %s" % (key, ref["issues"]))
    theirs = {t["currency"]: dec(t["amount"]) for t in ans["totals"]}
    mine_t = {t["currency"]: dec(t["amount"]) for t in ref["totals"]}
    if mine_t != theirs:
        out.append("%s: totals: reference calculator %s, evidence %s" % (key, mine_t, theirs))

    # 4. EUR amounts from the totals and the stored ECB rates.
    try:
        a = amounts(ans)
    except CheckFailed as e:
        out.append("%s: %s" % (key, e))
        return out
    if a["eur_total"] != dec(r["eur_total"]):
        out.append("%s: eur_total %s, evidence gives %s" % (key, r["eur_total"], a["eur_total"]))
    for col, comp in PARTS.items():
        if col in r and a["components"][comp] != dec(r[col] or "0"):
            out.append("%s: %s %s, evidence gives %s" % (key, col, r[col], a["components"][comp]))
    if a["rounding"] != dec(r["eur_rounding"] or "0"):
        out.append("%s: eur_rounding %s, evidence gives %s" % (key, r["eur_rounding"], a["rounding"]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--month")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    rows = series.read(open(path("series", "index.csv"), encoding="utf-8").read())
    months = sorted({r["month"] for r in rows})
    want = set(months) if a.all else {a.month or months[-1]}
    entries, stored, problems = stored_datasets()
    orct = orct_module()
    n = 0
    for r in rows:
        if r["month"] not in want or r["lane"] == "BASKET" or r["basket"] != BASKET:
            continue
        if r["correction_of"]:
            # A correction's evidence is stored under its own release tag: the tag it corrects
            # (YYYY-MM, then YYYY-MM.1, ...) plus one.
            prev = r["correction_of"]
            tag = "%s.%d" % (r["month"], int(prev.split(".")[1]) + 1 if "." in prev else 1)
            ev = path("evidence", "corrections", tag, r["lane"], r["truck"] + ".json")
        else:
            ev = path("evidence", r["month"], r["lane"], r["truck"] + ".json")
        if not os.path.exists(ev):
            problems.append("%s %s %s: no evidence file" % (r["month"], r["lane"], r["truck"]))
            continue
        feed, docs = row_feed(r, entries, stored)
        problems += check_row(r, ev, feed, docs, orct)
        n += 1
    for p in problems:
        print(p)
    print("%d rows of %s checked, %d problems" % (n, ", ".join(sorted(want)) if len(want) < 4 else "%d months" % len(want),
                                                    len(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
