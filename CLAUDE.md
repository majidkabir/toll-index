# Handover for Claude sessions

Read first. Last updated 2026-12-10.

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
- Tests: `ORCT_DIR=<orct checkout at pins.json's commit> python3 -m unittest -v tests.test_tollindex`
  (a stand-in carbon-cost in tests/fakecc.py).

## Open items (2026-12-10)

1. Done 2026-12-11: carbon-cost v0.129.0 has `/v1/carbon-cost/usage`, `/usage/price` and the feed
   at `/v1/rates/index.json`; v0.129.1 (SI coverage by section) pinned in pins.json.
2. He must add the repository secret `SOOTCASE_API_KEY` (an API key of a sootcase.org account) for Freeze.
3. Freeze: push `checks/freeze-run` with `date=<latest first Tuesday>`, `lanes=all`, `regimes=yes`;
   review every lane's route (countries, no ferries) before the first publication.
4. First publication = launch: months 2024-01 to the latest, base 2026-01.
5. Zenodo DOI: he enables the repo on zenodo.org (like carbon-cost) if he wants one.
