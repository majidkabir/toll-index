"""Price one lane for one truck on one valuation date, with every check of methodology § 9."""
import importlib.util
import json
import os
from decimal import Decimal

from .common import PRICED_KINDS, cents, dec, path
from .redate import Feed, redate, same_events

COMPONENTS = ["infrastructure", "air", "noise", "air_noise", "co2", "toll"]


class Blocked(Exception):
    """The row can't be published (methodology § 8, no guesses)."""


class CheckFailed(Exception):
    """carbon-cost and an independent check disagree: stop, a person must look."""


def orct_module():
    """ORCT's reference calculator (tools/orct_calc.py of the pinned majidkabir/orct commit)."""
    d = os.environ.get("ORCT_DIR", path(".orct"))
    p = os.path.join(d, "tools", "orct_calc.py")
    spec = importlib.util.spec_from_file_location("orct_calc", p)
    if spec is None or not os.path.exists(p):
        raise RuntimeError("ORCT reference calculator not found at %s (set ORCT_DIR)" % p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def priced_usage(frozen):
    """The part of a frozen usage file the index prices: events of the kinds of § 2, no quantities."""
    usage, meta = frozen["usage"], frozen["events_meta"]
    if len(meta) != len(usage.get("events") or []):
        raise CheckFailed("events_meta doesn't match the usage's events")
    events = [e for e, m in zip(usage["events"], meta) if m["kind"] in PRICED_KINDS]
    out = {k: v for k, v in usage.items() if k not in ("events", "quantities")}
    out["events"] = events
    return out


class Pricer:
    def __init__(self, client, orct=None):
        self.client = client
        self.orct = orct or orct_module()
        self.feed_index = client.feed()
        self.feed = Feed(self.feed_index, lambda f, h: json.loads(client.rate_file(f, h)))
        self.datasets = {}  # sha256 -> bytes, every dataset any priced row used

    def price(self, frozen, day, truck):
        """Prices a frozen usage file for one truck on a date. Returns (raw answer bytes, answer, row
        amounts). Raises Blocked or CheckFailed."""
        usage = priced_usage(frozen)
        raw, ans = self.client.price(usage, day, truck)
        issues = ans.get("issues") or []
        if not ans.get("complete") or issues:
            raise Blocked("; ".join("%s: %s" % (i.get("code"), i.get("message")) for i in issues)
                          or "carbon-cost says incomplete")
        if ans.get("date") != day.isoformat():
            raise CheckFailed("answer is for %s, asked %s" % (ans.get("date"), day))

        # Check 2: independent re-dating.
        mine, my_issues = redate(usage, day, self.feed)
        if my_issues:
            raise CheckFailed("independent re-dating found issues carbon-cost didn't: %s" % my_issues)
        diff = same_events(mine, ans["usage"])
        if diff:
            raise CheckFailed("re-dated usages differ: %s" % diff)

        # Datasets: every one named, from the feed, by SHA-256.
        docs = []
        for d in ans["datasets"]:
            b = self.client.rate_file(d["file"], d["sha256"])
            self.datasets[d["sha256"]] = b
            docs.append(json.loads(b))
        named = {e["dataset"] for e in ans["usage"]["events"]}
        if named != {d["id"] for d in ans["datasets"]}:
            raise CheckFailed("datasets listed don't match the usage's")

        # Check 1: ORCT's reference calculator on the same usage and files.
        ref = self.orct.calculate(docs, ans["usage"])
        if not ref["complete"]:
            raise CheckFailed("reference calculator: incomplete: %s" % ref["issues"])
        mine_tot = {t["currency"]: dec(t["amount"]) for t in ref["totals"]}
        theirs = {t["currency"]: dec(t["amount"]) for t in ans["totals"]}
        if mine_tot != theirs:
            raise CheckFailed("totals differ: reference %s, carbon-cost %s" % (mine_tot, theirs))

        return raw, ans, amounts(ans)


def amounts(ans):
    """Row amounts from a priced answer, checked to add up (methodology § 6, § 9 check 4).

    eur_total: each currency's statement total x its rate, rounded to the cent, added up.
    Parts: each part's line amounts x rate, rounded to the cent; rounding = total - parts."""
    # EUR per unit = 1 / the ECB's units per EUR; kept as the ECB's number, divided at the end.
    per_eur = {"EUR": Decimal(1)}
    for r in ans["rates"]:
        if r["currency"] == "EUR" or dec(r["per_eur"]) <= 0:
            raise CheckFailed("bad rate %s" % r)
        per_eur[r["currency"]] = dec(r["per_eur"])
    rates = per_eur
    totals = {t["currency"]: dec(t["amount"]) for t in ans["totals"]}
    if set(totals) - set(rates):
        raise CheckFailed("no EUR rate for %s" % sorted(set(totals) - set(rates)))
    by_cur, raw_comp, by_country = {}, {c: Decimal(0) for c in COMPONENTS}, {}
    for l in ans["lines"]:
        amt, cur, comp = dec(l["amount"]), l["currency"], l["component"]
        if comp not in raw_comp:
            raise CheckFailed("unknown component %s" % comp)
        if cur not in rates:
            raise CheckFailed("line in %s without a rate" % cur)
        by_cur[cur] = by_cur.get(cur, Decimal(0)) + amt
        raw_comp[comp] += amt / rates[cur]
        k = (l["country"], cur)
        by_country[k] = by_country.get(k, Decimal(0)) + amt
    for cur, tot in totals.items():
        # The statement's total is its lines rounded per currency (ORCT 8.7): never off by a cent or more.
        if abs(tot - by_cur.get(cur, Decimal(0))) >= Decimal("0.01"):
            raise CheckFailed("%s total %s, lines add up to %s" % (cur, tot, by_cur.get(cur)))
    eur_total = sum((cents(tot / rates[cur]) for cur, tot in totals.items()), Decimal(0))
    comp = {c: cents(v) for c, v in raw_comp.items()}
    rounding = eur_total - sum(comp.values())
    if abs(rounding) > Decimal("0.05"):
        raise CheckFailed("parts differ from the total by %s EUR" % rounding)
    return {"eur_total": eur_total, "components": comp, "rounding": rounding, "totals": totals,
            "rates": rates, "by_country": {k: (a, cents(a / rates[k[1]])) for k, a in by_country.items()}}


def eur_at(totals, base_rates):
    """A row's EUR total at the base month's rates (units per EUR; methodology § 6)."""
    s = Decimal(0)
    for cur, tot in totals.items():
        if cur not in base_rates:
            raise Blocked("no base-month EUR rate for %s" % cur)
        s += cents(tot / base_rates[cur])
    return s
