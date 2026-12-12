#!/usr/bin/env python3
"""Builds the release assets (docs/release-format.md) into dist/.

  release.py --tag TAG [--today YYYY-MM-DD]

dist/toll-index.tar.gz (one top folder toll-index/, files sorted, times and owners fixed, so the same
content gives the same bytes) and dist/SHA256SUMS.
"""
import argparse
import gzip
import io
import json
import os
import re
import sys
import tarfile
from datetime import date
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tollindex import series  # noqa: E402
from tollindex.common import BASE_MONTH, BASKET, ROOT, add_months, dec, lanes, path, sha256_bytes, trucks  # noqa: E402

INCLUDE = ["methodology.md", "changes.md", "clauses", "basket", "series", "evidence", "usages"]


def change(a, b):
    """Percent change from b to a, two decimals; empty when either is empty."""
    if not a or not b or dec(b) == 0:
        return ""
    return format(((dec(a) / dec(b) - 1) * 100).quantize(Decimal("0.01")), "f")


def changes_list(text, n=6):
    out = []
    for block in re.split(r"(?m)^## ", text)[1:]:
        title, _, body = block.partition("\n")
        out.append({"title": title.strip(), "text": body.strip()})
        if len(out) == n:
            break
    return out


def summary(tag, today, data_release=None):
    rows = series.read(open(path("series", "index.csv"), encoding="utf-8").read())
    latest = series.latest(rows)
    month = max(r["month"] for r in rows)
    mine = [r for k, r in latest.items() if k[1] == month]
    out = []
    for r in sorted(mine, key=lambda r: (r["lane"] != "BASKET", r["lane"], r["truck"])):
        prev = latest.get((BASKET, add_months(month, -1), r["lane"], r["truck"]))
        year = latest.get((BASKET, add_months(month, -12), r["lane"], r["truck"]))
        out.append({"lane": r["lane"], "truck": r["truck"], "eur_total": r["eur_total"], "eur_co2": r["eur_co2"],
                    "index_total": r["index_total"], "index_excl_co2": r["index_excl_co2"],
                    "index_base_fx": r["index_base_fx"],
                    "change_1m": change(r["index_total"], prev and prev["index_total"]),
                    "change_12m": change(r["index_total"], year and year["index_total"])})
    pins = json.load(open(path("pins.json"), encoding="utf-8"))
    return {
        "tag": tag, "published": today.isoformat(),
        # The release whose numbers these are: the tag itself, or for a text-only site-N release
        # the data release before it. Cite this one (docs/release-format.md).
        "data_release": data_release or {"tag": tag, "published": today.isoformat()},
        "basket": BASKET, "base_month": BASE_MONTH,
        "latest_month": month, "valuation_date": mine[0]["valuation_date"],
        "final_from": max(r["final_from"] for r in mine),
        "carbon_cost": pins["carbon_cost"], "orct": pins["orct"],
        "lanes": [{"id": l["id"], "name": l["name"], "countries": l["expected_countries"]} for l in lanes()],
        "trucks": [{"id": t["id"], "name": t["name"]} for t in trucks()],
        "latest": out,
        "changes": changes_list(open(path("changes.md"), encoding="utf-8").read()),
    }


def add(tar, name, data):
    ti = tarfile.TarInfo(name)
    ti.size, ti.mtime, ti.mode, ti.uid, ti.gid, ti.uname, ti.gname = len(data), 0, 0o644, 0, 0, "", ""
    tar.addfile(ti, io.BytesIO(data))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--today", default=date.today().isoformat())
    ap.add_argument("--data-release", help="site-N only: tag of the data release before it")
    ap.add_argument("--data-published", help="site-N only: that release's publication date")
    a = ap.parse_args()
    data_release = None
    if a.tag.startswith("site-"):
        if not (a.data_release and a.data_published) or a.data_release.startswith("site-"):
            sys.exit("a site-N release needs --data-release and --data-published of the data release before it")
        date.fromisoformat(a.data_published)
        data_release = {"tag": a.data_release, "published": a.data_published}
    files = []
    for top in INCLUDE:
        p = path(top)
        if os.path.isfile(p):
            files.append(top)
        elif os.path.isdir(p):
            for root, _, names in os.walk(p):
                for n in names:
                    if not n.endswith(".tmp"):
                        files.append(os.path.relpath(os.path.join(root, n), ROOT))
    files.sort()
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tar:
        rel = json.dumps(summary(a.tag, date.fromisoformat(a.today), data_release), ensure_ascii=False, indent=1).encode() + b"\n"
        add(tar, "toll-index/release.json", rel)
        for f in files:
            add(tar, "toll-index/" + f.replace(os.sep, "/"), open(path(f), "rb").read())
        # series/index.json: the same rows as series/index.csv, as JSON (docs/release-format.md).
        rows = series.read(open(path("series", "index.csv"), encoding="utf-8").read())
        add(tar, "toll-index/series/index.json",
            json.dumps(rows, ensure_ascii=False, indent=0).encode() + b"\n")
    gz = io.BytesIO()
    with gzip.GzipFile(fileobj=gz, mode="wb", mtime=0, filename="") as g:
        g.write(raw.getvalue())
    os.makedirs(path("dist"), exist_ok=True)
    data = gz.getvalue()
    with open(path("dist", "toll-index.tar.gz"), "wb") as f:
        f.write(data)
    with open(path("dist", "SHA256SUMS"), "w") as f:
        f.write("%s  toll-index.tar.gz\n" % sha256_bytes(data))
    print("dist/toll-index.tar.gz: %d files, %d bytes" % (len(files) + 1, len(data)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
