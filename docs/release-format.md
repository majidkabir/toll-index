# Release format

Each publication is a GitHub release of this repository. Readers (the sootcase.org pages,
anyone else) use only the release assets, never the repository's branch.

## Assets

| Asset | What |
| --- | --- |
| `toll-index.tar.gz` | Everything below, under one top folder `toll-index/` |
| `SHA256SUMS` | `sha256sum` line for `toll-index.tar.gz` |

Tag: `YYYY-MM` for a monthly publication (`2027-01`), `YYYY-MM.N` for a correction inside the
correction window (`2027-01.1`; one that corrects several months is tagged with the newest one's), `site-N` for a release that only changes text (methodology,
clauses), not numbers. A `site-N` release carries the numbers of the data release before it and
names it in `release.json` (`data_release`). **Cite the data release** (`YYYY-MM` or `YYYY-MM.N`),
never `site-N`: "Toll index, basket v1, release 2027-01 (published 2027-01-06)".

## Contents of `toll-index/`

| Path | What |
| --- | --- |
| `release.json` | Summary for pages (below) |
| `methodology.md` | The rules (Markdown) |
| `changes.md` | What changed each month and why, newest first |
| `clauses/en.md`, `clauses/da.md`, `clauses/de.md` | Clause templates (not translated by machine) |
| `basket/v1/lanes.json`, `basket/v1/trucks.json` | The basket |
| `series/index.csv`, `series/index.json` | One row per basket, month, lane, truck (below); the JSON has the same rows as objects, every value a string as in the CSV |
| `series/by_country.csv` | Amounts per country of every row |
| `series/forward.csv` | Announced tariffs priced on their start dates (not index values) |
| `evidence/YYYY-MM/<lane>/<truck>.json` | carbon-cost's priced answer for that row |
| `evidence/corrections/<tag>/<lane>/<truck>.json` | The priced answer behind a correction row, under its month's correction tag (`YYYY-MM.N`, the row's month) |
| `evidence/datasets/<sha256>.orct.json` | Every tariff dataset used, by its SHA-256 |
| `usages/v1/<lane>/<date>.json` | The frozen usages of a lane, each used from its date on (see methodology) |

## `series/index.csv`

UTF-8, comma-separated, header row, `.` decimals, one row per (`basket`, `month`, `lane`, `truck`).

| Column | What |
| --- | --- |
| `basket` | `v1` |
| `month` | `YYYY-MM` |
| `valuation_date` | The day priced: the first Tuesday of the month |
| `lane` | Lane id, or `BASKET` for the sum of all lanes |
| `truck` | Truck id |
| `eur_total` | All charges in EUR: each currency's total (as the tariffs round it) ÷ the ECB euro rate of the valuation date (units per euro), rounded to the cent, added up |
| `eur_infrastructure`, `eur_air`, `eur_noise`, `eur_air_noise`, `eur_co2`, `eur_toll` | Its parts (`toll` = tolls the law doesn't split), each rounded to the cent |
| `eur_rounding` | `eur_total` minus the rounded parts (a cent or two: totals are rounded per currency, parts on their own) |
| `eur_total_base_fx` | `eur_total` with every currency at the base month's ECB rates (`evidence/2026-01/base_fx.json`) |
| `index_total` | `eur_total` ÷ base month's `eur_total` × 100, 2 decimals |
| `index_excl_co2` | (`eur_total` − `eur_co2`) ÷ the same in the base month × 100 |
| `index_base_fx` | `eur_total_base_fx` ÷ base month's `eur_total` × 100 |
| `published` | Date first published |
| `final_from` | First day the value is final: `published` + 10 days. Before it, a correction can still follow |
| `correction_of` | Empty, or the tag this row corrects: its month's tag (`YYYY-MM`, then `YYYY-MM.1`, ...). A correction release can correct several months (a corrected base month changes every month's index); it is tagged with its newest month's correction tag |
| `carbon_cost` | carbon-cost release that priced it |
| `datasets` | SHA-256 of the datasets used, `;`-separated |

An index is empty when its base value is 0 (for example zero-emission trucks exempt in the base
month). Rows are never edited or removed: a correction is a new row with `correction_of` set,
and readers take the newest row per key.

## `release.json`

```json
{
  "tag": "2027-01",
  "published": "2027-01-06",
  "data_release": {"tag": "2027-01", "published": "2027-01-06"},
  "basket": "v1",
  "base_month": "2026-01",
  "latest_month": "2027-01",
  "valuation_date": "2027-01-05",
  "final_from": "2027-01-16",
  "carbon_cost": "v0.131.0",
  "lanes": [{"id": "padborg-hamburg", "name": "Padborg – Hamburg", "countries": ["DK", "DE"]}],
  "trucks": [{"id": "artic40-c1", "name": "40 t articulated, 5 axles, Euro VI, CO2 class 1"}],
  "latest": [{"lane": "BASKET", "truck": "artic40-c1", "eur_total": "…", "index_total": "…",
              "change_1m": "…", "change_12m": "…", "eur_co2": "…"}],
  "changes": [{"month": "2027-01", "text": "…"}]
}
```
