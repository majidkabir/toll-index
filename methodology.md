# Toll index: methodology

Basket v1. Version 1.0, December 2026.

## 1. What it measures

What a truck pays in **legal road charges** on fixed lanes, priced once a month with the
tariffs in force that day. The lanes, the routes, the trucks and the rules stay fixed, so
the index moves only when a law or a public tariff changes, or, in the EUR series, when an
exchange rate moves.

It is meant as a neutral reference that a shipper and a carrier can name in a contract to
adjust the toll part of a freight price. It is not what any one carrier pays: carriers use
other routes, other trucks, discounts and untolled roads.

## 2. What is included

Included, at list price (no operator discounts, no account or tag prices):

- km-based tolls and their legal parts (infrastructure, air pollution, noise, CO2);
- section, entry–exit and point tolls on the lanes' motorways, bridges and tunnels, charged by
  a public toll charger or the company running the road for the state;
- time-based road user charges (vignettes and the like), for the days the trip needs.

Left out:

- ferries, and EU ETS charges on ferries;
- taxes and carbon prices on fuel (national CO2 taxes, ETS2 from 2028). Fuel clauses in freight
  contracts usually follow fuel prices that already contain them; counting them here would
  count them twice;
- congestion, low-emission and environmental-zone charges (the lanes start and end outside
  such zones);
- VAT (tolls are priced without VAT).

## 3. The basket

`basket/v1/lanes.json` lists 16 lanes between and within Denmark, Germany, the Netherlands,
Belgium, Austria, Czechia, Poland, Slovakia, Hungary, Slovenia and Switzerland: the countries
whose tariffs carbon-cost has from 2024 to now with no gap. A lane is one trip from an origin to
a destination, departing at 10:00 local time, with the driving and rest times of Regulation (EC)
561/2006.

How the lanes were chosen. The only fixed rule is the country list above: a country whose
tariffs aren't there for every month since January 2024 would break the series, so France, Italy,
Spain and others are left out until they are. Within those countries the lanes were picked so that:

- every one of the 11 countries is on at least one lane, so a tariff change in any of them shows;
- both regions of Belgium (Flanders, Wallonia), Denmark's bridge tolls (Storebælt) and Poland's
  privately run A2 motorway are on a lane, as they are charged apart from the national toll;
- the main North Sea ports are on lanes (Rotterdam, Antwerp, Hamburg);
- some lanes stay in one country (Hamburg – Munich, Warsaw – Katowice, Basel – Chiasso across
  the Alps) and some cross borders, as most international road freight does.

The lanes were **not** chosen or weighted by how much freight runs on them: there is no open
source for freight volumes per lane. `BASKET` is the plain sum of the 16 lanes, so it moves most
with the lanes that cost the most: for the 40 t diesel truck in December 2026, Basel – Chiasso,
Duisburg – Linz and Hamburg – Munich were 44% of it. For a contract,
a lane close to the real route usually tracks its tolls better than `BASKET`.

`basket/v1/trucks.json` lists three trucks: a 40 t articulated truck with 5 axles, Euro VI,
CO2 emission class 1 (the diesel reference); the same truck in CO2 class 5 (zero-emission); and
an 18 t rigid truck with 2 axles, Euro VI, CO2 class 1. Each truck is priced on the same route
of the lane. The classes are fixed: a real truck can be moved to another class by its toll
charger, the basket's trucks never are.

## 4. Frozen routes and usages

Each lane was routed once, for the 40 t articulated truck, on its freeze date, by Sootcase and
carbon-cost. The result is stored as an **ORCT 0.3 usage**: the toll objects the trip uses (a
km-toll network with its km, toll sections, toll stations, days in a vignette country) with
their times. It is in `usages/v1/<lane>/<date>.json`, together with the route itself.

Every month, that usage is moved to the valuation date (whole days, same local time of day)
and priced with the tariff datasets in force on that date. A newer map, a moved toll station
or a new version of the software cannot change it.

When a country replaces a scheme with one that charges other objects (for example a vignette
replaced by a km toll), the old usage cannot be priced under the new scheme. The lane then
gets a new usage file, derived from the **same stored route** on the new scheme's first
valuation date, and `changes.md` says so. A lane's file is used from its date on; months
before the earliest file use the earliest file.

## 5. Valuation

- Valuation date: the **first Tuesday of the month**. Departure 10:00 at the origin.
- Tariffs: the datasets of carbon-cost (ORCT 0.3) in force on each charge's local date, from the
  carbon-cost release named in `pins.json`. Each morning a newer carbon-cost release is tried and
  used only if it reproduces the last three published months (§ 9, check 6); if it doesn't, an
  issue in this repository says why and the old release stays.
- A tariff change that carbon-cost doesn't have yet on the valuation date can't be seen by the
  index. If it is found within the 10 days a value is provisional, the value is corrected (§ 8);
  after that, `changes.md` describes it and the value stays.
- Calculation: ORCT 0.3 clause 8, by carbon-cost, checked by ORCT's reference calculator (§ 9).
- A tariff that starts after the valuation date counts from the next month.

## 6. Currencies

Each charge is priced in its own currency, and each currency's total is rounded as its tariffs
say (ORCT clause 8.7). The EUR series divides each currency's total by the ECB euro reference
rate (units per euro, as the ECB publishes it) of the valuation date, or of the last ECB day
before it, and rounds half-even to the cent. A trip charged
only in EUR is therefore exactly its legal total.

The parts (infrastructure, air, noise, CO2, …) are converted and rounded each on its own;
`eur_rounding` holds the cent or two by which they differ from the total.

`eur_total_base_fx` converts every month at the base month's rates instead, so it shows tariff
changes only, without exchange-rate moves.

### The CO2 part

`eur_co2` holds the CO2 part only where the tariff data gives it as a part of its own. In the
data of basket v1 that is:

| Country | CO2 part separate |
| --- | --- |
| Austria, Germany, Hungary | all months |
| Denmark | from January 2025 (km toll) |
| Slovakia | from July 2025 |
| Netherlands | from July 2026 (km toll) |
| Belgium, Czechia, Poland, Slovenia, Switzerland | no: the toll is one amount (`eur_toll`) |

So `index_excl_co2` leaves out the CO2 parts in this table and nothing else. Where a country's
rate depends on the CO2 class but its tariff is published as one amount (for example Flanders
since 1 July 2026), the CO2-related part stays in `index_excl_co2`. A contract that wants to
leave CO2 out on a lane through such a country should use `index_total` and say so, or pick a lane
without it. If the data later gives a separate CO2 part for such a country, that is announced in
`changes.md` before its first month.

## 7. Index values

Base: **January 2026 = 100** (valuation date 6 January 2026), for each lane and truck.

- `index_total` = `eur_total` ÷ `eur_total` of the base month × 100
- `index_excl_co2` = (`eur_total` − `eur_co2`) ÷ the same in the base month × 100
- `index_base_fx` = `eur_total_base_fx` ÷ `eur_total` of the base month × 100

Index values are rounded half-even to two decimals; amounts are kept in cents. Where the base
value is 0 (for example a zero-emission truck that paid nothing in a country in January 2026),
the index is left empty and only amounts are published.

`BASKET` is one trip on every lane: the sum of the lanes' amounts, indexed the same way.

The months from January 2024 to the first publication were calculated at launch with the
same rules and published then; they are marked in `changes.md`.
Where the tariff data can't price a lane in a month before the base month (a tariff not yet in
the data), that lane and `BASKET` stay empty for that month; `changes.md` lists them.

## 8. Publication

- Each month, the day after the valuation date, as a GitHub release of this repository tagged
  `YYYY-MM` and on sootcase.org/toll-index. Format: `docs/release-format.md`.
- A value is **provisional for 10 days** (`final_from` = published + 10 days). Inside that time an
  error found is corrected by a new row with `correction_of` set, released as `YYYY-MM.N`. After it,
  the value is final: an error found later is described in `changes.md`, the value stays.
- Published rows are never edited or removed. The checks refuse any release that would.
- **No guesses.** When a tariff in force on the valuation date is missing from the data, or a toll
  object of a lane's usage can't be priced, that lane's row (and `BASKET`) is not published for
  the month. It is published later, inside the month, once the data is complete; otherwise the
  month stays empty and `changes.md` says why.
- Tariffs already announced are priced on their start dates in `series/forward.csv`. Those are
  not index values.

## 9. Checks

Every publication runs these, and fails on any difference:

1. Two independent calculations: carbon-cost prices each usage, and ORCT's reference calculator
   (a separate implementation of the same standard) prices the same re-dated usage with the same
   dataset files. Totals must be equal to the cent.
2. Independent re-dating: the tool here moves each usage to the valuation date and picks the
   datasets in force by itself; carbon-cost's re-dated usage must be the same.
3. Every dataset used is stored by its SHA-256 in `evidence/datasets/`, and every row's priced
   answer in `evidence/`, so anyone can repeat the calculation without carbon-cost and offline:
   in an unpacked release, with the tools of this repository at the release's tag and ORCT at
   the commit in `release.json`, run `ORCT_DIR=<orct> TOLL_INDEX_ROOT=<release> python3
   tools/verify.py --all` and `python3 tools/check.py`.
4. Parts add up to totals, `BASKET` to the sum of its lanes, indices to their formulas.
5. Append-only: no published row changes.
6. A new carbon-cost version is only used after it reproduces the last three published months
   exactly.

## 10. Changes to the method

The basket and the rules above are fixed for basket v1. A change of lanes, trucks or rules makes
a new basket (`v2`), announced at least 3 months before its first month, and v1 goes on being
published next to it for at least 12 months. Corrections of facts (a tariff entered wrongly in
the data) are not changes of method.

## 11. Administration

Run by Sootcase (sootcase.org), a free, non-commercial project run by one person, who works in
the logistics industry. The index has no inputs chosen by hand: public tariffs, a fixed basket
and the rules above. Questions and error reports: GitHub issues of this repository.

No warranty. The index is not legal or financial advice. It is not a benchmark under Regulation
(EU) 2016/1011 as amended by Regulation (EU) 2025/914 (non-significant benchmarks are outside its
scope since 1 January 2026).

Tariff data: carbon-cost (MIT), from the public acts and tariffs each dataset cites. Route data ©
OpenStreetMap contributors (ODbL). Index values, methodology and clause templates: CC BY 4.0.

## 12. Using it in a contract

`clauses/` has templates in English, Danish and German: a toll surcharge that moves with
`index_total` (or `index_excl_co2`, or `index_base_fx`) of one lane or the basket, for one truck,
using final values, with fallbacks if the index is late or ends. Have them checked by a lawyer
for your contract and law.
