# Toll index

What a truck pays in legal road charges on 16 fixed European lanes, priced every month with the
tariffs in force that day. Lanes, routes, trucks and rules stay fixed, so only a change in a law or
a public tariff moves it. Meant as a neutral reference for toll clauses in freight contracts.

**Status:** published monthly since December 2026 (first release `2026-12`: January 2024 to December 2026, base January 2026 = 100).

- How it works: [methodology.md](methodology.md)
- What changed each month: [changes.md](changes.md)
- Clause templates (EN, DA, DE): [clauses/](clauses/)
- Data format of the releases: [docs/release-format.md](docs/release-format.md)
- Published at sootcase.org/toll-index and as [releases](../../releases)

## How it is made

| Step | Where |
| --- | --- |
| Freeze each lane's route once, as an ORCT 0.3 usage | `tools/freeze.py`, workflow Freeze (push `checks/freeze-run`) |
| Each month: re-date the usages, price them, check, publish | `tools/publish.py`, workflow Publish (daily) |
| Announced tariffs on their start dates | `tools/forward.py` → `series/forward.csv` |
| Append-only and sum checks | `tools/check.py`, workflow CI |
| Recompute a release offline, without carbon-cost | `tools/verify.py` (ORCT's reference calculator only) |
| Try each new carbon-cost release, pin it if it reproduces | workflow Pin bump (daily, or push `checks/pin-run`) |
| New carbon-cost release must reproduce the last 3 months | `tools/check_pin.py`, workflow Pin check |
| Release assets | `tools/release.py` |

Prices come from [carbon-cost](https://github.com/majidkabir/carbon-cost) (pinned in
`pins.json`); every row is checked against [ORCT](https://github.com/majidkabir/orct)'s reference
calculator and an independent re-dating. Tests: `ORCT_DIR=<orct checkout> python3 -m unittest -v tests.test_tollindex`.

Requirements this repo asked of other repos: [docs/requirements/](docs/requirements/).

## Licence

Code MIT ([LICENSE](LICENSE)); index values, methodology and clauses CC BY 4.0
([LICENSE-DATA.md](LICENSE-DATA.md)). No warranty; not legal advice.
