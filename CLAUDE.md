# Handover for Claude sessions

Read first. Last updated 2026-12-13.

## What this is

A monthly index of legal truck road charges on 16 fixed lanes (basket v1), for toll clauses in
freight contracts. Owner: Majid Ghafouri (GitHub `majidkabir`). Rules: methodology.md. Release
format: docs/release-format.md. Published as GitHub releases; sootcase.org/toll-index shows them
(built in majidkabir/sootcase-deploy from docs/requirements/sootcase-deploy-toll-index.md).

## The owner's rules

- Short answers. Check every change from every role (reader, procurement/legal, statistician,
  carbon-cost and gate maintainers) before it goes in. Only stop for decisions that are really his.
- Merge your own PRs once checks pass (`gh api -X PUT repos/majidkabir/toll-index/pulls/<n>/merge
  -f merge_method=squash`) and run workflows yourself (push the trigger files in checks/).
- Never invent facts. Nothing about his employer in this repo.
- **Published rows and files are never edited.** CI refuses it (`tools/check.py --base`).

## How it works

- `usages/v1/<lane>/<date>.json`: frozen ORCT usages (carbon-cost's export answer, raw).
- `tools/publish.py` (workflow Publish, daily 06:17 UTC): prices due months via carbon-cost
  (pinned in pins.json, run as its Docker image), checks every row against ORCT's reference
  calculator and an independent re-dating (`tools/tollindex/redate.py`), appends rows, commits,
  releases. Blocked rows (missing tariffs) wait; the month is retried until the next valuation date.
- Pin bump (daily 05:41 UTC, `checks/pin-run`): tries the latest carbon-cost release with `check_pin.py`; pins it if the
  last 3 months reproduce, else opens an issue. Site release (`checks/site-run`): text-only `site-N`; its release.json names the data release it carries
  (`data_release`), which is what readers cite and sootcase.org shows.
- `tools/verify.py`: recomputes a release offline (ORCT reference calculator, stored datasets and rates).
- Tests: `ORCT_DIR=<orct checkout at pins.json's commit> python3 -m unittest -v tests.test_tollindex`
  (a stand-in carbon-cost in tests/fakecc.py).

## Status (2026-12-11)

- Launched 2026-12-11: release `2026-12` = months 2024-01 to 2026-12, base 2026-01 = 100, 16 lanes x 3 trucks,
  carbon-cost v0.129.1. Routes frozen on 2026-12-01 (`usages/v1/*/2026-12-01.json`), checked: tolls only, no ferries,
  countries as expected.
- Gaps: berlin-poznan 2024-01 to 2024-03 (at launch carbon-cost had the A2 Świecko–Konin tariffs only from 2024-03-11),
  so BASKET is empty those months. carbon-cost v0.129.5 (pinned 2026-12-13) has them from 2023-03-09; the months stay
  empty (§ 8, noted in changes.md).
- January 2027 (valuation 2027-01-05): carbon-cost v0.129.4 (pinned 2026-12-13) has the 2027 tables for Hungary
  (vienna-budapest; the 2026 rates +1.3% CPI, matching the toll collector's published table) and the Storebælt bridge
  (taastrup-aarhus; its 2027 price list). The row needs the ECB rate of 5 January, so it publishes on 6 January.
  If Hungary adopts its draft list of new tolled sections from 2027, its table needs rebuilding.
- German zero-emission trucks are 0: carbon-cost's DE table exempts CO2 class 5 until 2031-06-30.
- `forward.py` prices future start dates with ORCT's reference calculator (no ECB rate exists for a future day);
  EUR at the latest valuation date's rates (`rates_of`).
- `index_excl_co2` leaves out only CO2 parts the data separates (AT, DE, HU; DK from 2025-01; SK from 2025-07; NL from
  2026-07). BE (Flanders' CO2 surcharge since 2026-07), CZ, PL, SI, CH are one amount: methodology § 6 says so.
- Correction 2026-12.1 (2026-12-18): Berlin – Poznań's A2 was category 3 and with VAT; carbon-cost v0.129.8 prices it
  category 4 (axles of vehicle + trailer, as plazas count) without VAT. `publish.py --correct all` corrected every month
  (base month included). Independent check of the rates against official tables: DE, AT, CH, NL, PL e-TOLL, Storebælt OK.
- Zenodo DOI: he can enable the repo on zenodo.org if he wants one.
