# carbon-cost: export a trip's toll usage and price it on another date

Requested by [toll-index](https://github.com/majidkabir/toll-index), December 2026.

## Why

The toll index prices the same fixed trips every month with the tariffs in force that month.
Only a change in a law or a tariff may move an index value. A newer route, a moved toll
station, a new road class in OpenStreetMap or a carbon-cost code change must not.

carbon-cost already turns a trip into ORCT 0.3 usages and prices them with `orct.Calculate`
(`cost/tolls.go`, `pricer.price`), and already finds the dataset in force on a day and the same
object in another version (`pricer.versions`, `sameObject`). This request exposes those two
steps: export the usage of a trip once, and price that stored usage on any later date.

## R1 Export a trip's usage

`POST /v1/carbon-cost/usage` and CLI `carbon-cost usage` take exactly the single-trip request of
`POST /v1/carbon-cost` (same fields, flags and defaults) and return:

```json
{
  "carbon_cost": "v0.131.0",
  "request": { "...": "the request as carbon-cost read it, defaults filled in" },
  "path": [[9.42, 54.83], "..."],
  "country_km": {"DK": 1.2, "DE": 158.3},
  "region_km": {},
  "usage": { "orct_usage": "0.3", "vehicle": {}, "payment": [], "events": [], "quantities": [] },
  "events_meta": [{"kind": "road_toll", "country": "DE", "region": ""}],
  "quantities_meta": [{"kind": "fuel_co2", "country": "DE"}],
  "datasets": [{"id": "carbon-cost/de/2024-07-01", "version": null, "file": "de/de-2024-07-01.orct.json", "sha256": "…"}],
  "outside_usage": [{"charge": "ferry_ets", "reason": "priced from EU MRV ship data, not an ORCT dataset"}],
  "statement": { "orct_statement": "0.3", "complete": true, "lines": [], "totals": [], "issues": [] },
  "complete": true,
  "provenance": { "...": "as /v1/carbon-cost gives it" }
}
```

1. `usage` holds every event and quantity carbon-cost passes to `orct.Calculate` for this trip,
   all batches merged into one usage, sorted (dataset, time, object) so the same trip gives the
   same file. Times are RFC 3339 with offset, as now.
2. `events_meta[i]` / `quantities_meta[i]` describe `usage.events[i]` / `usage.quantities[i]`:
   `kind` = `road_toll`, `ferry_fare`, `area_charge` or `fuel_co2` (carbon-cost's `lineMeta.charge`),
   `country`, `region` (ISO 3166-2 where the dataset is regional, else empty).
3. `datasets` lists every dataset the usage names: id, `version`, its file path under
   `tariffs/data` (the same path `/v1/rates/<file>` serves) and the SHA-256 of that file's bytes.
4. `outside_usage` lists every charge of the trip that carbon-cost prices without an ORCT dataset
   (ferry ETS from MRV, ETS2, anything else), with the reason. Empty list when there is none.
5. `statement` is `orct.Calculate(datasets, usage)` for this usage on the trip's own date.
6. `path` is the route the usage came from (the one priced; the request's own `path` when given).

## R2 Price a stored usage on another date

`POST /v1/carbon-cost/usage/price` and CLI `carbon-cost usage-price` take:

```json
{ "usage": { "orct_usage": "0.3", "...": "..." },
  "date": "2027-01-05",
  "truck": { "...": "optional, the same truck object as /v1/carbon-cost" },
  "include_quantities": false }
```

1. **Re-dating.** Every event and quantity moves by the same whole number of days, so that the
   earliest event's local date (in its dataset's time zone) becomes `date`. Each event keeps its
   local time of day (compute in local time, so a DST change between the dates moves nothing).
2. **Version.** Each event then names the dataset of its scheme in force on its new local date
   (the logic of `pricer.versions`) and the same object in that version (`sameObject`).
   An object with no match, or a day with no dataset of the scheme, is an issue in the answer
   and makes `complete` false. Nothing is dropped silently and no other object is guessed.
3. **Vehicle.** With `truck`, `usage.vehicle` becomes `vehicleOf(truck)` (the same mapping as
   `/v1/carbon-cost`). Without it the usage's own vehicle is kept. Payment stays as in the usage
   (empty = list prices, no operator discounts).
4. **Quantities** are left out unless `include_quantities` is true.
5. **No routing.** It never calls Sootcase, so it works with no `SOOTCASE_URL`.
6. **Rates.** For every currency of the totals other than EUR, the ECB euro reference rate as the
   ECB publishes it (units of the currency per EUR, e.g. DKK `7.4604`) of `date`, or of the last ECB
   day before it (`rate_date`). If that rate isn't known, it is an error, never a
   guess. carbon-cost doesn't convert amounts: the toll index converts each currency's total
   itself (rounding the total, not each line, so a EUR trip stays exactly its legal total).
7. **Deterministic.** The same input and the same carbon-cost release give byte-identical output.

Answer:

```json
{
  "carbon_cost": "v0.131.0",
  "date": "2027-01-05",
  "usage": { "...": "the re-dated usage exactly as priced" },
  "datasets": [{"id": "…", "version": null, "file": "…", "sha256": "…"}],
  "statement": { "orct_statement": "0.3", "...": "..." },
  "lines": [{"kind": "road_toll", "country": "DE", "region": "", "dataset": "…", "charge": "…",
             "component": "infrastructure", "currency": "EUR", "amount": "46.5775"}],
  "totals": [{"currency": "EUR", "amount": "104.57"}],
  "rates": [{"currency": "DKK", "per_eur": "7.4604", "rate_date": "2027-01-05"}],
  "complete": true,
  "issues": []
}
```

`lines` are the statement's lines, one for one, with `amount` exactly as the statement gives it
(not rounded), `kind`/`country`/`region` from the event behind the line (a rule or rounding line
takes its charge's), and `component` by the mapping of `componentOf` (`toll` for unsplit tolls).
`totals` are the statement's totals.

## R3 Tests

1. Identity: for trips across every country with tariffs, `usage-price(usage(trip on D), D)` gives
   the same totals as `usage(trip on D).statement`, and the same road toll, ferry fare and area
   charge lines as `POST /v1/carbon-cost` for that trip on D.
2. Version change: a usage exported on 2026-12-01 priced on a date after a scheme's new dataset
   (e.g. DK 2025-01-01 vs 2024, DE 2024-07-01, NL 2026-07-01) equals `/v1/carbon-cost` on that date
   with the same `path`, where no object changed.
3. Reference calculator: a CI job checks out `majidkabir/orct`, runs `tools/orct_calc.py` on the
   re-dated usages of at least 20 varied trips with the dataset files they name, and requires the
   same totals and lines (as decimals) as carbon-cost's statement.
4. A gone object and a date with no dataset each give an issue and `complete: false`.
5. DST: a usage exported in winter priced on a summer date keeps every event's local time.

## R4 Docs and release

README (API and CLI), generated OpenAPI, then a release as usual.
The public site's gate refuses a carbon-cost POST it doesn't meter: metering of the two new
endpoints is requested from sootcase-deploy separately. Nothing about the toll index goes into
carbon-cost's own pages.
