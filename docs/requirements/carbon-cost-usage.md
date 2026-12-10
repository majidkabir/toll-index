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
  "request": { "...": "the request as carbon-cost decoded it, date filled in" },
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

1. `usage` holds every event and quantity carbon-cost passes to `orct.Calculate` for this trip
   (after `pricer.versions`), all batches merged into one usage in the order carbon-cost passes
   them, stably grouped by dataset, so the same trip gives the same file. Not re-sorted by time
   and object: ORCT pairs an `od` trip's `entry` and `exit` "in time order", both calculators
   keep the usage's order for equal times, and an untimed trip has every event at noon.
   Times are RFC 3339 with offset, as now.
   An ORCT usage has one vehicle and one payment: a trip carbon-cost prices with more than one
   (a fare by the load on board, each leg of a round at its own load) is refused with 422, not
   exported with one of them.
2. `events_meta[i]` / `quantities_meta[i]` describe `usage.events[i]` / `usage.quantities[i]`:
   `kind` = `road_toll`, `ferry_fare`, `area_charge` or `fuel_co2` (carbon-cost's `lineMeta.charge`),
   `country`, `region` (ISO 3166-2 where the dataset is regional, else empty): the line the use
   goes to in `/v1/carbon-cost`.
3. `datasets` lists every dataset the usage names: id, `version` (the ORCT header's, else null),
   its file path under `tariffs/data` (the same path `/v1/rates/<file>` serves) and the SHA-256
   of that file's bytes.
4. `outside_usage` lists every charge of the trip that carbon-cost prices without an ORCT dataset
   (`ferry_ets`, `ferry_uk_ets`, `ets2`: lines of `/v1/carbon-cost` not from an ORCT dataset), with
   its country where known and the reason. Empty list when there is none. (The CO2 price inside
   the diesel price with `fuel_purchases` is part of the fuel's cost, not a charge line: not here.)
5. `statement` is `orct.Calculate(datasets, usage)` for this usage on the trip's own date.
   `complete` is `/v1/carbon-cost`'s for the trip (a missing table, an untimed congestion tax).
6. `path` is the route the usage came from (the one priced; the request's own `path` when given).
7. **Feed.** `GET /v1/rates/index.json` serves the release's ORCT feed (`tariffs/data/index.json`,
   spec clause 11: each dataset's id, scheme, file, valid_from, valid_to and sha256), the file
   the toll index re-dates from and checks files against. `GET /v1/rates` stays the list it is.

## R2 Price a stored usage on another date

`POST /v1/carbon-cost/usage/price` and CLI `carbon-cost usage-price` take:

```json
{ "usage": { "orct_usage": "0.3", "...": "..." },
  "events_meta": "optional: R1's, one per event",
  "date": "2027-01-05",
  "truck": { "...": "optional, the same truck object as /v1/carbon-cost" },
  "include_quantities": false }
```

`events_meta` / `quantities_meta` are optional (R1's, one per event / quantity, when the usage
is sent whole). Without them a use's `kind`, `country` and `region` come from its dataset: its
country and region; `road_toll` for a toll, `ferry_fare` for a crossing its table marks as a
ferry and `road_toll` for another crossing, `area_charge` for a zone, `fuel_co2` for a fuel CO2
price: the same as R1 gives (a test checks it).

1. **Re-dating.** Every event and quantity moves by the same whole number of days, so that the
   earliest event's local date (in its dataset's time zone; the earliest quantity's when there
   are no events) becomes `date`. Each keeps its local time of day (compute in local time, so a
   DST change between the dates moves nothing).
2. **Version.** Each event then names the dataset of its scheme in force on its new local date
   and the same object in that version: `pricer.versions` itself, run on each dataset's events
   (tickets by their time basis, `included_in` uses with their ticket, overlays' objects,
   `sameObject`). An object with no match is priced as gone (the calculator's `unknown_object`
   issue); a use on a day with no dataset of its scheme is left out of the priced usage and is
   an issue (`no_dataset`). Either makes `complete` false. Nothing is dropped silently and no
   other object is guessed. A scheme charging nothing on that day (a `no_charge` dataset) prices
   its uses at nothing, said in `notes`.
3. **Vehicle.** With `truck`, `usage.vehicle` becomes `vehicleOf(truck)` (the same mapping as
   `/v1/carbon-cost`), keeping the usage's `load_kg` (the cargo, not the truck). Without it the
   usage's own vehicle is kept. Payment stays as in the usage (empty = list prices, no operator
   discounts).
4. **Quantities** are left out unless `include_quantities` is true.
5. **No routing.** It never calls Sootcase, so it works with no `SOOTCASE_URL`.
6. **Rates.** For every currency of the totals other than EUR, the ECB euro reference rate as the
   ECB publishes it (units of the currency per EUR, e.g. DKK `7.4604`) of `date`, or of the last ECB
   day before it (`rate_date`). The release's own rates where they reach `date`, else the ECB's
   published history (`eurofxref-hist-90d.xml`, then `eurofxref-hist.xml`) fetched for it: a
   pinned release must still price the months after it was built, and the ECB never revises a
   published rate, so the answer stays the same. If that rate isn't known (no ECB day on or
   before `date` in reach, the ECB unreachable), it is an error, never a guess, and never
   today's rate for another day. carbon-cost doesn't convert amounts: the toll index converts each currency's total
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
  "issues": [],
  "notes": []
}
```

`lines` are the statement's lines, one for one, with `amount` exactly as the statement gives it
(not rounded), `kind`/`country`/`region` from the event behind the line (a rule or rounding line
takes its charge's), and `component` one of `infrastructure`, `air`, `noise`, `air_noise`,
`co2`, `toll`: the mapping of `componentOf` by the charge's ORCT `component` alone
(`air_pollution` → `air`, `air_pollution_noise` → `air_noise`, `co2` and `carbon_price` → `co2`,
`toll` for point, od and area charges and every other component), not its `component_label`
(`/v1/carbon-cost` shows labels such as BE's `km_charge`, CH's and DK's own, which aren't
parts the index has). `totals` are the statement's totals. `issues` are the statement's and the
re-dating's (`no_dataset`).

## R3 Tests

1. Identity: for trips across every country with tariffs, `usage-price(usage(trip on D), D)` gives
   the same totals as `usage(trip on D).statement`, and the same road toll, ferry fare and area
   charge amounts as `POST /v1/carbon-cost` for that trip on D, summed by (kind, country, region,
   currency) to the cent (`/v1/carbon-cost` merges a part's lines and splits factor surcharges
   into lines of their own, so its lines aren't one per statement line); the kinds, countries
   and regions derived from datasets equal R1's `events_meta`.
2. Version change: a usage exported on 2026-12-01 priced on a day when another dataset of a
   scheme is in force, earlier or later (DK on 2025-06-03 and 2027-01-05, DE on 2024-06-04, NL
   on 2026-08-04), equals `/v1/carbon-cost` on that date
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
