#!/usr/bin/env python3
"""Checks the published data (methodology § 9, checks 3-5). Run by CI on every push and PR.

  check.py [--base GIT_REF]

With --base, also checks that nothing published at that ref was changed or removed: rows of
series/index.csv and series/by_country.csv, and files under usages/ and evidence/.
"""
import argparse
import csv
import io
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tollindex import series  # noqa: E402
from tollindex.common import BASE_MONTH, BASKET, ROOT, dec, final_from, lanes, path, sha256_bytes, trucks  # noqa: E402
from tollindex.pricing import amounts  # noqa: E402
from datetime import date  # noqa: E402
from decimal import Decimal  # noqa: E402

FROZEN_DIRS = ("usages/", "evidence/")


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def at_ref(ref, file):
    r = git("show", "%s:%s" % (ref, file))
    return r.stdout if r.returncode == 0 else ""


def read(file):
    p = path(file)
    return open(p, encoding="utf-8").read() if os.path.exists(p) else ""


def csv_rows(text):
    return list(csv.DictReader(io.StringIO(text))) if text.strip() else []


def check_base(ref):
    problems = []
    old, new = series.read(at_ref(ref, "series/index.csv")), series.read(read("series/index.csv"))
    problems += ["index.csv: " + p for p in series.append_only(old, new)]
    oc, nc = csv_rows(at_ref(ref, "series/by_country.csv")), csv_rows(read("series/by_country.csv"))
    if nc[:len(oc)] != oc:
        problems.append("by_country.csv: a published row was changed or removed")
    r = git("diff", "--name-status", "--no-renames", ref, "--", *FROZEN_DIRS)
    if r.returncode != 0:
        problems.append("git diff failed: %s" % r.stderr.strip())
    for line in r.stdout.splitlines():
        status, _, f = line.partition("\t")
        if status != "A":
            problems.append("%s was %s: published files are never changed" %
                            (f, {"M": "modified", "D": "deleted"}.get(status, status)))
    return problems


def check_data():
    problems = []
    rows = series.read(read("series/index.csv"))
    if not rows:
        return problems
    latest = series.latest(rows)
    lane_ids = [l["id"] for l in lanes()]
    truck_ids = [t["id"] for t in trucks()]
    # Each row's index was computed against the base-month row current when it was published: the
    # newest one published on or before it (a correction of the base month changes later rows' base).
    base_rows = {}
    for b in rows:
        if b["basket"] == BASKET and b["month"] == BASE_MONTH:
            base_rows.setdefault((b["lane"], b["truck"]), []).append(b)

    def base_of(r):
        cands = [b for b in base_rows.get((r["lane"], r["truck"]), []) if b["published"] <= r["published"]]
        if not cands:
            return None
        b = max(cands, key=lambda b: (b["published"], b["correction_of"] != "", b["correction_of"]))
        return (dec(b["eur_total"]), dec(b["eur_co2"]))

    for r in rows:
        k = (r["lane"], r["truck"])
        bases = {k: base_of(r)} if base_of(r) is not None else {}
        if r["lane"] not in lane_ids + ["BASKET"] or r["truck"] not in truck_ids:
            problems.append("unknown lane or truck: %s" % (series.key(r),))
            continue
        if k not in bases:
            problems.append("%s has no base-month row" % (series.key(r),))
            continue
        problems += series.check_row(r, bases[k])
        if r["final_from"] != final_from(date.fromisoformat(r["published"])).isoformat() and not r["correction_of"]:
            problems.append("%s: final_from isn't published + 10 days" % (series.key(r),))
        for sha in filter(None, r["datasets"].split(";")):
            p = path("evidence", "datasets", sha + ".orct.json")
            if not os.path.exists(p):
                problems.append("%s: dataset %s not in evidence" % (series.key(r), sha))
            elif sha256_bytes(open(p, "rb").read()) != sha:
                problems.append("evidence/datasets/%s.orct.json doesn't match its SHA-256" % sha)
        if r["lane"] != "BASKET":
            ev = path("evidence", r["month"], r["lane"], r["truck"] + ".json")
            if r["correction_of"]:
                # A correction's evidence is under its own tag: the corrected one plus one.
                prev = r["correction_of"]
                tag = "%s.%d" % (r["month"], int(prev.split(".")[1]) + 1 if "." in prev else 1)
                ev = path("evidence", "corrections", tag, r["lane"], r["truck"] + ".json")
            if not os.path.exists(ev):
                problems.append("%s: no evidence file" % (series.key(r),))
            else:
                ans = json.load(open(ev, encoding="utf-8"), parse_float=Decimal)
                total = amounts(ans)["eur_total"]
                if total != dec(r["eur_total"]):
                    problems.append("%s: evidence gives %s EUR" % (series.key(r), total))
    for (b, month, lane, t), r in latest.items():
        if lane != "BASKET":
            continue
        parts = [latest.get((b, month, l, t)) for l in lane_ids]
        if any(p is None for p in parts):
            problems.append("BASKET %s %s published without every lane" % (month, t))
            continue
        for c in ("eur_total", "eur_co2", "eur_rounding", "eur_total_base_fx"):
            s = sum(dec(p[c]) for p in parts)
            if s != dec(r[c]):
                problems.append("BASKET %s %s: %s is %s, lanes add up to %s" % (month, t, c, r[c], s))
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base")
    a = ap.parse_args()
    problems = check_data()
    if a.base:
        problems += check_base(a.base)
    for p in problems:
        print("PROBLEM: " + p)
    print("%d problems" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
