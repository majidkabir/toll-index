"""series/index.csv: columns, reading, writing, index formulas and the append-only rule."""
import csv
import io
from decimal import ROUND_HALF_EVEN, Decimal

from .common import dec, fmt

COLUMNS = ["basket", "month", "valuation_date", "lane", "truck", "eur_total", "eur_infrastructure",
           "eur_air", "eur_noise", "eur_air_noise", "eur_co2", "eur_toll", "eur_rounding", "eur_total_base_fx",
           "index_total", "index_excl_co2", "index_base_fx", "published", "final_from",
           "correction_of", "carbon_cost", "datasets"]
KEY = ("basket", "month", "lane", "truck", "correction_of")
BY_COUNTRY = ["basket", "month", "lane", "truck", "country", "currency", "amount", "eur", "published", "correction_of"]


def read(text):
    if not text.strip():
        return []
    r = csv.DictReader(io.StringIO(text))
    if r.fieldnames != COLUMNS:
        raise ValueError("index.csv columns are %s, expected %s" % (r.fieldnames, COLUMNS))
    return list(r)


def write(rows, columns=COLUMNS):
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=columns, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return out.getvalue()


def key(r):
    return tuple(r[k] for k in KEY)


def append_only(old_rows, new_rows):
    """Problems if new_rows doesn't keep every old row unchanged, in place, or repeats a key."""
    problems = []
    if new_rows[:len(old_rows)] != old_rows:
        for i, o in enumerate(old_rows):
            if i >= len(new_rows):
                problems.append("row %d removed: %s" % (i + 2, key(o)))
                break
            if new_rows[i] != o:
                problems.append("row %d changed: %s" % (i + 2, key(o)))
                break
    seen = set()
    for r in new_rows:
        if key(r) in seen:
            problems.append("key repeated: %s" % (key(r),))
        seen.add(key(r))
    return problems


def latest(rows):
    """The newest row per (basket, month, lane, truck): a correction replaces what it corrects."""
    out = {}
    for r in rows:
        out[(r["basket"], r["month"], r["lane"], r["truck"])] = r
    return out


def index_value(value, base):
    """value / base x 100, two decimals half-even; empty when the base is 0."""
    if base == 0:
        return ""
    return format((Decimal(100) * value / base).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN), "f")


def make_row(basket, month, day, lane, truck, amounts, eur_base_fx, base, published, final_from,
             carbon_cost, datasets, correction_of=""):
    """One row. amounts: the pricing amounts; base: the base month's (eur_total, eur_co2) for this
    lane and truck, as Decimals."""
    comp = amounts["components"]
    total = amounts["eur_total"]
    base_total, base_co2 = base
    return {
        "basket": basket, "month": month, "valuation_date": day.isoformat(), "lane": lane, "truck": truck,
        "eur_total": fmt(total),
        "eur_infrastructure": fmt(comp["infrastructure"]), "eur_air": fmt(comp["air"]),
        "eur_noise": fmt(comp["noise"]), "eur_air_noise": fmt(comp["air_noise"]),
        "eur_co2": fmt(comp["co2"]), "eur_toll": fmt(comp["toll"]), "eur_rounding": fmt(amounts["rounding"]),
        "eur_total_base_fx": fmt(eur_base_fx),
        "index_total": index_value(total, base_total),
        "index_excl_co2": index_value(total - comp["co2"], base_total - base_co2),
        "index_base_fx": index_value(eur_base_fx, base_total),
        "published": published.isoformat(), "final_from": final_from.isoformat(),
        "correction_of": correction_of, "carbon_cost": carbon_cost,
        "datasets": ";".join(sorted(datasets)),
    }


def check_row(r, base):
    """Recomputes a row's sums and indices (§ 9 check 4). base = (eur_total, eur_co2) of the base row."""
    problems = []
    parts = sum(dec(r[c]) for c in ("eur_infrastructure", "eur_air", "eur_noise", "eur_air_noise",
                                    "eur_co2", "eur_toll", "eur_rounding"))
    if parts != dec(r["eur_total"]):
        problems.append("%s: parts add up to %s, total %s" % (key(r), parts, r["eur_total"]))
    bt, bc = base
    expect = {
        "index_total": index_value(dec(r["eur_total"]), bt),
        "index_excl_co2": index_value(dec(r["eur_total"]) - dec(r["eur_co2"]), bt - bc),
        "index_base_fx": index_value(dec(r["eur_total_base_fx"]), bt),
    }
    for c, v in expect.items():
        if r[c] != v:
            problems.append("%s: %s is %s, formula gives %s" % (key(r), c, r[c], v))
    return problems
