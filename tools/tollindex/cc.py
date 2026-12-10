"""Client for a carbon-cost server (its requirement docs/requirements/carbon-cost-usage.md)."""
import json
import time
import urllib.error
import urllib.request
from decimal import Decimal

from .common import sha256_bytes


def parse(b):
    """JSON with every non-integer number as an exact Decimal."""
    return json.loads(b, parse_float=Decimal)


class CarbonCost:
    def __init__(self, base, timeout=300):
        self.base = base.rstrip("/")
        self.timeout = timeout
        self._files = {}

    def _call(self, method, path, body=None):
        data = None
        headers = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body, default=_number).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    return r.read()
            except urllib.error.HTTPError as e:
                msg = e.read().decode("utf-8", "replace")[:2000]
                if e.code >= 500 and attempt < 2:
                    time.sleep(2 + attempt * 3)
                    continue
                raise RuntimeError("%s %s: HTTP %d: %s" % (method, path, e.code, msg)) from None
            except urllib.error.URLError:
                if attempt < 2:
                    time.sleep(2 + attempt * 3)
                    continue
                raise
        raise AssertionError("unreachable")

    def feed(self):
        return parse(self._call("GET", "/v1/rates/index.json"))

    def rate_file(self, file, sha256):
        """A dataset file by its feed path, checked against its SHA-256."""
        if file not in self._files:
            b = self._call("GET", "/v1/rates/" + file)
            got = sha256_bytes(b)
            if got != sha256:
                raise RuntimeError("dataset %s: SHA-256 %s, feed says %s" % (file, got, sha256))
            self._files[file] = b
        return self._files[file]

    def usage(self, request):
        b = self._call("POST", "/v1/carbon-cost/usage", request)
        return b, parse(b)

    def price(self, usage, day, truck=None):
        body = {"usage": usage, "date": day.isoformat(), "include_quantities": False}
        if truck is not None:
            body["truck"] = truck
        b = self._call("POST", "/v1/carbon-cost/usage/price", body)
        return b, parse(b)


def _number(o):
    """Writes a Decimal as a JSON number. A float writes back its shortest form (repr), so a
    decimal that is a float's shortest form (any up to 15 digits, and carbon-cost's km such as
    58.571000000000005) reads back the same; any other is refused, never rounded."""
    if isinstance(o, Decimal):
        f = float(o)
        if Decimal(repr(f)) != o:
            raise ValueError("number not exactly a JSON float: %s" % o)
        return f
    raise TypeError("not JSON: %r" % (o,))
