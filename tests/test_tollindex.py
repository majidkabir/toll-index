"""Tests: dates, re-dating, series rules, and the whole flow against a stand-in carbon-cost.

Needs ORCT_DIR: a checkout of majidkabir/orct (pins.json's commit). Run: python3 -m unittest -v tests
"""
import csv
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from datetime import date
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
TOOLS = os.path.join(REPO, "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)

from tollindex import series  # noqa: E402
from tollindex.common import first_tuesday, last_valued_month, months  # noqa: E402
from tollindex.redate import Feed, redate, same_events  # noqa: E402

ORCT = os.environ.get("ORCT_DIR", os.path.join(REPO, ".orct"))
os.environ["ORCT_DIR"] = ORCT


def orct_feed():
    data = os.path.join(ORCT, "data", "carbon-cost")
    index = json.load(open(os.path.join(data, "index.json")))
    return Feed(index, lambda f, h: json.load(open(os.path.join(data, f))))


class Dates(unittest.TestCase):
    def test_first_tuesday(self):
        self.assertEqual(first_tuesday("2026-01"), date(2026, 1, 6))
        self.assertEqual(first_tuesday("2024-01"), date(2024, 1, 2))
        self.assertEqual(first_tuesday("2026-12"), date(2026, 12, 1))
        self.assertEqual(first_tuesday("2027-01"), date(2027, 1, 5))

    def test_last_valued(self):
        self.assertEqual(last_valued_month(date(2027, 1, 5)), "2026-12")  # valuation day itself: not yet
        self.assertEqual(last_valued_month(date(2027, 1, 6)), "2027-01")

    def test_months(self):
        self.assertEqual(months("2025-11", "2026-02"), ["2025-11", "2025-12", "2026-01", "2026-02"])


class Numbers(unittest.TestCase):
    def test_km_as_carbon_cost_writes_it(self):
        from tollindex.cc import _number, parse
        b = b'{"km": 58.571000000000005, "o": {"x": 0.3333333333333333}, "n": 12.5}'
        self.assertEqual(json.dumps(parse(b), default=_number).encode(), b)
        with self.assertRaises(ValueError):
            _number(Decimal("0.10000000000000000001"))


class Redate(unittest.TestCase):
    def test_version_and_dst(self):
        feed = orct_feed()
        usage = {"orct_usage": "0.3", "vehicle": {}, "events": [
            {"dataset": "carbon-cost/de/2023-12-01", "object": "roads", "time": "2024-01-02T23:30:00+01:00",
             "km": Decimal("10")},
            {"dataset": "carbon-cost/de/2023-12-01", "object": "roads", "time": "2024-01-03T00:30:00+01:00",
             "km": Decimal("5.5")}]}
        new, issues = redate(usage, date(2024, 7, 2), feed)
        self.assertEqual(issues, [])
        self.assertEqual([e["time"] for e in new["events"]], ["2024-07-02T23:30:00+02:00", "2024-07-03T00:30:00+02:00"])
        self.assertEqual({e["dataset"] for e in new["events"]}, {"carbon-cost/de/2024-07-01"})
        self.assertEqual(same_events(new, new), [])

    def test_gone_object(self):
        feed = orct_feed()
        usage = {"orct_usage": "0.3", "vehicle": {}, "events": [
            {"dataset": "carbon-cost/de/2024-07-01", "object": "no-such", "time": "2026-01-06T10:00:00+01:00"}]}
        _, issues = redate(usage, date(2026, 2, 3), feed)
        self.assertEqual([i["code"] for i in issues], ["object_gone"])

    def test_before_any_dataset(self):
        feed = orct_feed()
        usage = {"orct_usage": "0.3", "vehicle": {}, "events": [
            {"dataset": "carbon-cost/de/2024-07-01", "object": "roads", "time": "2026-01-06T10:00:00+01:00"}]}
        _, issues = redate(usage, date(2020, 1, 7), feed)
        self.assertEqual([i["code"] for i in issues], ["no_dataset"])


class Series(unittest.TestCase):
    def row(self, **kw):
        r = {c: "" for c in series.COLUMNS}
        r.update(basket="v1", month="2026-01", lane="a", truck="t")
        r.update(kw)
        return r

    def test_append_only(self):
        a, b = self.row(), self.row(month="2026-02")
        self.assertEqual(series.append_only([a], [a, b]), [])
        self.assertTrue(series.append_only([a, b], [a]))
        self.assertTrue(series.append_only([a], [dict(a, eur_total="1.00"), b]))
        self.assertTrue(series.append_only([a], [a, a]))
        self.assertEqual(series.append_only([a], [a, dict(a, correction_of="2026-01")]), [])

    def test_index_value(self):
        self.assertEqual(series.index_value(Decimal("110"), Decimal("100")), "110.00")
        self.assertEqual(series.index_value(Decimal("1"), Decimal("3")), "33.33")
        self.assertEqual(series.index_value(Decimal("5"), Decimal("0")), "")


def run(root, *args, env=None):
    e = dict(os.environ, TOLL_INDEX_ROOT=root, **(env or {}))
    r = subprocess.run([sys.executable, *args], cwd=root, env=e, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


class Flow(unittest.TestCase):
    """Freeze, launch, a later month, a correction, the release, every check."""

    @classmethod
    def setUpClass(cls):
        import fakecc
        cls.fake = fakecc.Fake()
        cls.srv, cls.url = fakecc.serve(cls.fake)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        self.root = tempfile.mkdtemp()
        shutil.copytree(TOOLS, os.path.join(self.root, "tools"))
        for f in ("methodology.md",):
            shutil.copy(os.path.join(REPO, f), self.root)
        shutil.copytree(os.path.join(REPO, "clauses"), os.path.join(self.root, "clauses"))
        b = os.path.join(self.root, "basket", "v1")
        os.makedirs(b)
        lanes = json.load(open(os.path.join(REPO, "basket", "v1", "lanes.json")))
        lanes["lanes"] = [
            {"id": "dk-de", "name": "DK – DE", "from": {"name": "Padborg", "lat": 54.8266, "lon": 9.358},
             "to": {"name": "Hamburg", "lat": 53.5511, "lon": 9.9937}, "expected_countries": ["DK", "DE"]},
            {"id": "de-de", "name": "DE – DE", "from": {"name": "DE Hamburg", "lat": 53.5511, "lon": 9.9937},
             "to": {"name": "Munich", "lat": 48.1371, "lon": 11.5754}, "expected_countries": ["DE"]}]
        json.dump(lanes, open(os.path.join(b, "lanes.json"), "w"))
        trucks = json.load(open(os.path.join(REPO, "basket", "v1", "trucks.json")))
        trucks["trucks"] = [t for t in trucks["trucks"] if t["id"] in ("artic40-c1", "rigid18-c1")]
        json.dump(trucks, open(os.path.join(b, "trucks.json"), "w"))
        json.dump({"carbon_cost": "v9.9.9-test", "orct": "test"}, open(os.path.join(self.root, "pins.json"), "w"))
        self.fake.tamper = None
        self.fake.block = None
        self.fake.rates = dict(__import__("fakecc").RATES)
        for c in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "start"]):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *c], cwd=self.root, check=True)

    def tearDown(self):
        shutil.rmtree(self.root)

    def commit(self, msg):
        for c in (["add", "-A"], ["commit", "-qm", msg]):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *c], cwd=self.root, check=True)

    def rows(self):
        return series.read(open(os.path.join(self.root, "series", "index.csv")).read())

    def test_flow(self):
        cc = "--carbon-cost=" + self.url
        code, out = run(self.root, "tools/freeze.py", "--date", "2026-12-01", "--regimes", cc)
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.exists(os.path.join(self.root, "usages", "v1", "dk-de", "2026-12-01.json")))
        self.commit("freeze")

        code, out = run(self.root, "tools/publish.py", "--today", "2026-12-02", cc)
        self.assertEqual(code, 0, out)
        rows = self.rows()
        got = {r["month"] for r in rows}
        self.assertEqual(got, set(months("2024-01", "2026-12")))
        self.assertEqual(len(rows), 36 * 3 * 2)  # months x (2 lanes + BASKET) x 2 trucks
        base = [r for r in rows if r["month"] == "2026-01"]
        self.assertTrue(all(r["index_total"] == "100.00" for r in base), base)
        dk = next(r for r in rows if r["month"] == "2026-12" and r["lane"] == "de-de" and r["truck"] == "artic40-c1")
        # 300.5 km at the German class-1 40 t rate (34.8 ct/km), cents half-even per part
        self.assertEqual(dk["eur_total"], "104.57")
        code, out = run(self.root, "tools/check.py", "--base", "HEAD")
        self.assertEqual(code, 0, out)
        self.commit("launch")

        # An error found in the launch's correction window, the base month included: every month
        # of the lane is corrected (its index too), each under its own month's tag; one release.
        self.fake.rates["DKK"] = Decimal("7.0000")
        code, out = run(self.root, "tools/publish.py", "--correct", "2026-01", "--today", "2026-12-05", cc)
        self.assertNotEqual(code, 0)
        self.assertIn("--correct all", out)
        code, out = run(self.root, "tools/publish.py", "--correct", "all", "--today", "2026-12-05", cc)
        self.assertEqual(code, 0, out)
        corr = [r for r in self.rows() if r["correction_of"]]
        self.assertEqual({r["month"] for r in corr}, set(months("2024-01", "2026-12")))
        self.assertTrue(all(r["correction_of"] == r["month"] and r["published"] == "2026-12-05"
                            and r["final_from"] == "2026-12-12" for r in corr), corr[:2])
        self.assertTrue(all(r["lane"] in ("dk-de", "BASKET") for r in corr))
        latest = series.latest(self.rows())
        self.assertTrue(all(r["index_total"] == "100.00" for k, r in latest.items() if k[1] == "2026-01"))
        self.assertEqual(open(os.path.join(self.root, ".release-tag")).read().strip(), "2026-12.1")
        self.assertTrue(os.path.exists(os.path.join(self.root, "evidence", "corrections", "2024-05.1", "dk-de", "artic40-c1.json")))
        code, out = run(self.root, "tools/check.py", "--base", "HEAD")
        self.assertEqual(code, 0, out)
        self.commit("correction of the launch")
        code, out = run(self.root, "tools/verify.py", "--all")
        self.assertEqual(code, 0, out)
        code, out = run(self.root, "tools/publish.py", "--correct", "all", "--today", "2026-12-13", cc)
        self.assertNotEqual(code, 0)

        # Nothing due the same day; January 2027 the day after its valuation date.
        code, out = run(self.root, "tools/publish.py", "--today", "2026-12-03", cc)
        self.assertIn("nothing due", out)
        code, out = run(self.root, "tools/publish.py", "--today", "2027-01-06", cc)
        self.assertEqual(code, 0, out)
        jan = [r for r in self.rows() if r["month"] == "2027-01"]
        self.assertEqual(len(jan), 6)
        self.assertIn("carbon-cost/dk/2027-01-05", open(os.path.join(self.root, "changes.md")).read())
        code, out = run(self.root, "tools/check.py", "--base", "HEAD")
        self.assertEqual(code, 0, out)
        self.commit("2027-01")

        # A correction inside the window appends rows; the old ones stay.
        self.fake.rates["DKK"] = Decimal("6.9000")
        code, out = run(self.root, "tools/publish.py", "--correct", "2027-01", "--today", "2027-01-08", cc)
        self.assertEqual(code, 0, out)
        corr = [r for r in self.rows() if r["correction_of"] and r["month"] == "2027-01"]
        self.assertTrue(corr and all(r["correction_of"] == "2027-01" for r in corr), corr)
        self.assertTrue(all(r["lane"] in ("dk-de", "BASKET") for r in corr))
        code, out = run(self.root, "tools/check.py", "--base", "HEAD")
        self.assertEqual(code, 0, out)
        self.assertEqual(open(os.path.join(self.root, ".release-tag")).read().strip(), "2027-01.1")
        self.commit("correction")
        # Anyone can recompute every row, corrections too, offline with the reference calculator.
        code, out = run(self.root, "tools/verify.py", "--all")
        self.assertEqual(code, 0, out)
        self.assertIn("0 problems", out)
        # Outside the window it is refused.
        code, out = run(self.root, "tools/publish.py", "--correct", "2027-01", "--today", "2027-01-16", cc)
        self.assertNotEqual(code, 0)
        self.assertIn("final", out)

        # The release: deterministic, with release.json.
        code, out = run(self.root, "tools/release.py", "--tag", "2027-01.1", "--today", "2027-01-08")
        self.assertEqual(code, 0, out)
        first = open(os.path.join(self.root, "dist", "toll-index.tar.gz"), "rb").read()
        run(self.root, "tools/release.py", "--tag", "2027-01.1", "--today", "2027-01-08")
        self.assertEqual(first, open(os.path.join(self.root, "dist", "toll-index.tar.gz"), "rb").read())
        with tarfile.open(fileobj=io.BytesIO(first)) as t:
            rel = json.load(t.extractfile("toll-index/release.json"))
            names = t.getnames()
        self.assertEqual(rel["latest_month"], "2027-01")
        self.assertIn("toll-index/series/index.csv", names)
        self.assertIn("toll-index/series/index.json", names)
        self.assertIn("toll-index/methodology.md", names)
        basket = next(x for x in rel["latest"] if x["lane"] == "BASKET" and x["truck"] == "artic40-c1")
        self.assertTrue(basket["change_1m"] != "")
        # A data release names itself as the release to cite.
        self.assertEqual(rel["data_release"], {"tag": "2027-01.1", "published": "2027-01-08"})
        # A text-only site-N release must name the data release whose numbers it carries.
        code, out = run(self.root, "tools/release.py", "--tag", "site-1", "--today", "2027-01-09")
        self.assertNotEqual(code, 0)
        code, out = run(self.root, "tools/release.py", "--tag", "site-1", "--today", "2027-01-09",
                        "--data-release", "2027-01.1", "--data-published", "2027-01-08")
        self.assertEqual(code, 0, out)
        with tarfile.open(os.path.join(self.root, "dist", "toll-index.tar.gz")) as t:
            rel = json.load(t.extractfile("toll-index/release.json"))
        self.assertEqual((rel["tag"], rel["data_release"]["tag"]), ("site-1", "2027-01.1"))

    def test_regime_from_the_stored_route(self):
        """A month the frozen usage can't price gets a usage of its own from the stored route
        (a path, so no ferry option: carbon-cost refuses both)."""
        cc = "--carbon-cost=" + self.url
        once = []
        self.fake.block = lambda body: body["date"] == "2024-01-02" and not once and not once.append(1)
        code, out = run(self.root, "tools/freeze.py", "--date", "2026-12-01", "--lanes", "dk-de", "--regimes", cc)
        self.assertEqual(code, 0, out)
        self.assertIn("dk-de: new usage from 2024-01-02", out)
        self.assertTrue(os.path.exists(os.path.join(self.root, "usages", "v1", "dk-de", "2024-01-02.json")))

    def test_regime_still_blocked_not_kept(self):
        """A month before the base month that can't be priced is a gap: its usage isn't kept, the
        freeze goes on and passes. From the base month on it is a failure."""
        cc = "--carbon-cost=" + self.url
        self.fake.block = lambda body: body["date"] == "2024-01-02"
        code, out = run(self.root, "tools/freeze.py", "--date", "2026-12-01", "--lanes", "dk-de", "--regimes", cc)
        self.assertEqual(code, 0, out)
        self.assertIn("::warning::GAP dk-de: 2024-01 to 2024-01", out)
        self.assertIn("derived usage still blocked", out)
        lane = os.path.join(self.root, "usages", "v1", "dk-de")
        self.assertEqual(sorted(os.listdir(lane)), ["2026-12-01.json"])
        self.fake.block = lambda body: body["date"] == "2026-02-03"
        code, out = run(self.root, "tools/freeze.py", "--date", "2026-12-01", "--lanes", "dk-de", "--regimes", cc)
        self.assertNotEqual(code, 0, out)
        self.assertIn("::error::FAILED dk-de: 2026-02", out)
        self.assertEqual(sorted(os.listdir(lane)), ["2026-12-01.json"])

    def test_late_lane(self):
        """A lane blocked on the day is published later in the month; BASKET only then."""
        cc = "--carbon-cost=" + self.url
        self.assertEqual(run(self.root, "tools/freeze.py", "--date", "2026-12-01", cc)[0], 0)
        self.assertEqual(run(self.root, "tools/publish.py", "--today", "2026-12-02", cc)[0], 0)
        self.commit("launch")
        self.fake.block = lambda body: body["date"] == "2027-01-05" and len(body["usage"]["events"]) == 1
        code, out = run(self.root, "tools/publish.py", "--today", "2027-01-06", cc)
        self.assertEqual(code, 0, out)
        jan = {(r["lane"], r["truck"]) for r in self.rows() if r["month"] == "2027-01"}
        self.assertEqual({l for l, _ in jan}, {"dk-de"})
        self.assertIn("Not published yet: de-de",
                      open(os.path.join(self.root, "changes.md")).read())
        self.commit("partial")
        self.fake.block = None
        code, out = run(self.root, "tools/publish.py", "--today", "2027-01-20", cc)
        self.assertEqual(code, 0, out)
        jan = {(r["lane"], r["truck"]) for r in self.rows() if r["month"] == "2027-01"}
        self.assertEqual({l for l, _ in jan}, {"dk-de", "de-de", "BASKET"})
        self.assertIn("2027-01: added on 2027-01-20", open(os.path.join(self.root, "changes.md")).read())
        code, out = run(self.root, "tools/check.py", "--base", "HEAD")
        self.assertEqual(code, 0, out)
        # After the next valuation date the month is no longer tried.
        self.commit("added")

    def test_tampering_stops_everything(self):
        cc = "--carbon-cost=" + self.url
        code, out = run(self.root, "tools/freeze.py", "--date", "2026-12-01", cc)
        self.assertEqual(code, 0, out)
        self.commit("freeze")

        def tamper(ans):
            ans["totals"] = [dict(t, amount=str(Decimal(t["amount"]) + Decimal("0.01"))) for t in ans["totals"]]
        self.fake.tamper = tamper
        code, out = run(self.root, "tools/publish.py", "--today", "2026-12-02", cc)
        self.assertNotEqual(code, 0)
        self.assertIn("differ", out)
        self.assertFalse(os.path.exists(os.path.join(self.root, "series", "index.csv")))

    def test_check_refuses_edits(self):
        cc = "--carbon-cost=" + self.url
        run(self.root, "tools/freeze.py", "--date", "2026-12-01", cc)
        self.assertEqual(run(self.root, "tools/publish.py", "--today", "2026-12-02", cc)[0], 0)
        self.commit("launch")
        p = os.path.join(self.root, "series", "index.csv")
        rows = list(csv.DictReader(open(p)))
        rows[5]["eur_total"] = "1.00"
        open(p, "w").write(series.write(rows))
        code, out = run(self.root, "tools/check.py", "--base", "HEAD")
        self.assertNotEqual(code, 0)
        self.assertIn("changed", out)
        subprocess.run(["git", "checkout", "-q", "--", "series"], cwd=self.root, check=True)
        u = os.path.join(self.root, "usages", "v1", "dk-de", "2026-12-01.json")
        open(u, "a").write(" ")
        code, out = run(self.root, "tools/check.py", "--base", "HEAD")
        self.assertIn("modified", out)


if __name__ == "__main__":
    unittest.main()
