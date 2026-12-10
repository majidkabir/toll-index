"""A stand-in carbon-cost server for the tests, answering as carbon-cost-usage.md says.

It serves ORCT's own datasets (ORCT_DIR/data/carbon-cost), prices with ORCT's reference
calculator and re-dates with tollindex.redate. Each lane gets a fixed toll usage per country:
the km below on each country's network object, one hour apart, from 10:00.
"""
import json
import os
import sys
import threading
from datetime import date, datetime, timedelta
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))

from tollindex.cc import _number, parse  # noqa: E402
from tollindex.common import sha256_bytes  # noqa: E402
from tollindex.pricing import orct_module  # noqa: E402
from tollindex.redate import Feed, format_time, redate  # noqa: E402

SCHEME = {"DK": "dk", "DE": "de"}
KM = {"DK": "4.2", "DE": "300.5"}
COMPONENT = {"infrastructure": "infrastructure", "air_pollution": "air", "noise": "noise",
             "air_pollution_noise": "air_noise", "co2": "co2", "carbon_price": "co2"}
RATES = {"DKK": Decimal("7.4604")}
VERSION = "v9.9.9-test"


class Fake:
    def __init__(self):
        self.data = os.path.join(os.environ["ORCT_DIR"], "data", "carbon-cost")
        self.index_bytes = open(os.path.join(self.data, "index.json"), "rb").read()
        self.index = json.loads(self.index_bytes)
        self.orct = orct_module()
        self.feed = Feed(self.index, lambda f, h: json.load(open(os.path.join(self.data, f), encoding="utf-8")))
        self.tamper = None  # set by a test: a function changing a price answer
        self.block = None   # set by a test: a function of the request body, True = answer incomplete
        self.rates = dict(RATES)

    def file(self, f):
        return open(os.path.join(self.data, f), "rb").read()

    def dataset_list(self, ids):
        out = []
        for i in sorted(ids):
            e = self.feed.by_id[i]
            out.append({"id": i, "version": None, "file": e["file"], "sha256": sha256_bytes(self.file(e["file"]))})
        return out

    def docs(self, ids):
        return [json.loads(self.file(self.feed.by_id[i]["file"])) for i in sorted(ids)]

    def usage(self, req):
        day = date.fromisoformat(req["date"])
        # A lane whose origin is named "DE …" is all in Germany; the others go DK, then DE.
        countries = ["DE"] if req["from"]["name"].startswith("DE ") else ["DK", "DE"]
        events, meta = [], []
        t = datetime.combine(day, datetime.strptime(req["time"], "%H:%M").time())
        for c in countries:
            cands = self.feed.in_force(SCHEME[c], day.isoformat())
            if len(cands) != 1:
                continue
            tz = ZoneInfo(self.feed.doc(cands[0]["id"])["dataset"]["timezone"])
            events.append({"dataset": cands[0]["id"], "object": "roads", "time": format_time(t.replace(tzinfo=tz)),
                           "km": Decimal(KM[c])})
            meta.append({"kind": "road_toll", "country": c, "region": ""})
            t += timedelta(hours=1)
        vehicle = vehicle_of(req["truck"])
        usage = {"orct_usage": "0.3", "vehicle": vehicle, "events": events, "quantities": []}
        ids = {e["dataset"] for e in events}
        st = self.orct.calculate(self.docs(ids), usage)
        path = req.get("path") or [[req["from"]["lon"], req["from"]["lat"]], [req["to"]["lon"], req["to"]["lat"]]]
        return {"carbon_cost": VERSION, "request": req, "path": path,
                "country_km": {c: Decimal(KM[c]) for c in countries}, "region_km": {},
                "usage": usage, "events_meta": meta, "quantities_meta": [], "datasets": self.dataset_list(ids),
                "outside_usage": [], "statement": clean(st), "complete": st["complete"] and len(events) == len(countries),
                "provenance": {}}

    def price(self, body):
        day = date.fromisoformat(body["date"])
        usage = body["usage"]
        if body.get("truck"):
            v = vehicle_of(body["truck"])
            if "load_kg" in (usage.get("vehicle") or {}):
                v["load_kg"] = usage["vehicle"]["load_kg"]  # the cargo, not the truck (R2.3)
            usage = dict(usage, vehicle=v)
        new, issues = redate(usage, day, self.feed)
        if self.block and self.block(body):
            issues = issues + [{"code": "no_dataset", "message": "test: tariff missing"}]
        ids = {e["dataset"] for e in new["events"]}
        if issues:
            return {"carbon_cost": VERSION, "date": day.isoformat(), "usage": new, "datasets": [], "statement": {},
                    "lines": [], "totals": [], "rates": [], "complete": False, "issues": issues}
        st = self.orct.calculate(self.docs(ids), new)
        lines = []
        for l in st["lines"]:
            ds = self.feed.by_id[l["dataset"]]
            lines.append({"kind": "road_toll", "country": ds["country"], "region": "", "dataset": l["dataset"],
                          "charge": l["charge"], "component": COMPONENT.get(l["component"], "toll"),
                          "currency": l["currency"], "amount": l["amount"]})
        rates = [{"currency": t["currency"], "per_eur": format(self.rates[t["currency"]], "f"),
                  "rate_date": day.isoformat()} for t in st["totals"] if t["currency"] != "EUR"]
        ans = {"carbon_cost": VERSION, "date": day.isoformat(), "usage": new, "datasets": self.dataset_list(ids),
               "statement": clean(st), "lines": lines, "totals": st["totals"], "rates": rates,
               "complete": st["complete"], "issues": st["issues"]}
        if self.tamper:
            self.tamper(ans)
        return ans


def clean(st):
    """The statement without the reference calculator's private members."""
    return json.loads(json.dumps(st, default=str, ensure_ascii=False).replace('"_event"', '"x_event"'))


def vehicle_of(t):
    v = {"train_mass_kg": t["max_mass_kg"], "train_axles": t["axles"], "axles": t.get("motor_axles") or t["axles"],
         "euro_class": str(t["euro"]), "co2_class": t["co2_class"], "train_length_m": t.get("length_m", 16.5),
         "energy": "electric" if t["co2_class"] == 5 else "diesel"}
    return v


def serve(fake):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, code, obj=None, raw=None):
            b = raw if raw is not None else json.dumps(obj, default=_number, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            if self.path == "/v1/rates/index.json":
                return self.reply(200, raw=fake.index_bytes)
            if self.path.startswith("/v1/rates/"):
                return self.reply(200, raw=fake.file(self.path[len("/v1/rates/"):]))
            self.reply(404, {"error": "not found"})

        def do_POST(self):
            body = parse(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path == "/v1/carbon-cost/usage":
                if "ferry" in body and ("path" in body or "country_km" in body):
                    # As carbon-cost answers it.
                    return self.reply(400, {"error": "ferry: not with path or country_km, which give the route"})
                return self.reply(200, fake.usage(body))
            if self.path == "/v1/carbon-cost/usage/price":
                return self.reply(200, fake.price(body))
            self.reply(404, {"error": "not found"})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]
