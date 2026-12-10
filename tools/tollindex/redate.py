"""Independent re-dating of an ORCT usage (methodology section 9, check 2).

carbon-cost re-dates a usage itself (its requirement R2). This module does the same from the
dataset feed alone, so the two can be compared: same datasets, same objects, same instants.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo


class Feed:
    """The ORCT feed (index.json, spec clause 11) and a loader for its dataset files."""

    def __init__(self, index, load_file):
        self.entries = index["datasets"]
        self.by_id = {e["id"]: e for e in self.entries}
        self._load_file = load_file
        self._docs = {}

    def doc(self, dataset_id):
        if dataset_id not in self._docs:
            e = self.by_id.get(dataset_id)
            if e is None:
                raise KeyError("dataset not in the feed: %s" % dataset_id)
            self._docs[dataset_id] = self._load_file(e["file"], e["sha256"])
        return self._docs[dataset_id]

    def in_force(self, scheme, day):
        """Feed entries of a scheme in force on a local date 'YYYY-MM-DD'."""
        return [e for e in self.entries if e["scheme"] == scheme and e["valid_from"] <= day
                and (e.get("valid_to") in (None, "") or day <= e["valid_to"])]


def parse_time(s):
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("event time without offset: %s" % s)
    return t


def format_time(t):
    """RFC 3339 as Go's time.RFC3339 writes it (Z for UTC)."""
    s = t.isoformat(timespec="seconds")
    return s[:-6] + "Z" if s.endswith("+00:00") else s


def redate(usage, target, feed):
    """Move every event of usage by whole days so the earliest event's local date is target
    (a date), keeping each event's local time of day; then point each event at its scheme's
    dataset in force on the new local date. Quantities are dropped.

    Returns (new_usage, issues). An issue is a dict with code and message; the usage is only
    complete when there are none.
    """
    events = usage.get("events") or []
    if not events:
        return dict(usage, events=[], quantities=[]), [{"code": "no_events", "message": "usage has no events"}]
    issues = []
    located = []
    for ev in events:
        doc = feed.doc(ev["dataset"])
        tz = ZoneInfo(doc["dataset"]["timezone"])
        t = parse_time(ev["time"])
        located.append((ev, doc, tz, t))
    _, _, tz0, t0 = min(located, key=lambda x: x[3])
    shift = (target - t0.astimezone(tz0).date()).days
    out = []
    for ev, doc, tz, t in located:
        local = t.astimezone(tz).replace(tzinfo=None) + timedelta(days=shift)
        new_t = local.replace(tzinfo=tz)
        day = new_t.date().isoformat()
        scheme = doc["dataset"]["scheme"]["id"]
        cands = feed.in_force(scheme, day)
        new = dict(ev, time=format_time(new_t))
        if len(cands) != 1:
            issues.append({"code": "no_dataset" if not cands else "ambiguous_dataset",
                           "message": "%s: %d datasets in force on %s" % (scheme, len(cands), day)})
            out.append(new)
            continue
        target_id = cands[0]["id"]
        new["dataset"] = target_id
        objs = {o["id"] for o in feed.doc(target_id)["charge_objects"]}
        if ev["object"] not in objs:
            issues.append({"code": "object_gone",
                           "message": "%s has no object %s" % (target_id, ev["object"])})
        out.append(new)
    new_usage = {k: v for k, v in usage.items() if k != "quantities"}
    new_usage["events"] = out
    return new_usage, issues


def event_key(ev):
    """What must match between two re-dated events: dataset, object, instant, km, role, overlays."""
    t = parse_time(ev["time"]).astimezone(timezone.utc)
    km = ev.get("km")
    overlays = tuple(sorted((k, num(v)) for k, v in (ev.get("overlays") or {}).items()))
    return (ev["dataset"], ev["object"], t, None if km is None else num(km), ev.get("role") or "", overlays)


def num(v):
    """A number read from JSON (load with parse_float=Decimal) as a normalized decimal string."""
    if isinstance(v, float):
        raise TypeError("float in a usage: load JSON with parse_float=Decimal")
    d = Decimal(str(v)).normalize()
    return format(d, "f")


def same_events(a, b):
    """Compares two usages' events as multisets; returns a list of differences (empty = same)."""
    ka = sorted(event_key(e) for e in a.get("events") or [])
    kb = sorted(event_key(e) for e in b.get("events") or [])
    if ka == kb:
        return []
    only_a = [k for k in ka if k not in kb]
    only_b = [k for k in kb if k not in ka]
    return ["only here: %s" % (only_a[:3],), "only in carbon-cost's: %s" % (only_b[:3],)]

