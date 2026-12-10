# sootcase-deploy: toll index pages on sootcase.org

Requested by [toll-index](https://github.com/majidkabir/toll-index), December 2026.

## Why

The toll index is published as GitHub releases of `majidkabir/toll-index` (public). People find
and cite it on sootcase.org. The gate shows it in the site's look and languages; the numbers
always come from the newest valid release, never typed into the gate.

## R1 Data from the releases

1. The gate serves the newest release of `majidkabir/toll-index` whose `toll-index.tar.gz` matches
   its `SHA256SUMS`. Release format: `docs/release-format.md` in that repo.
2. It picks up a new release within an hour, without a deploy and without a token (public repo,
   unauthenticated GitHub API, one request an hour). If the gate container can't reach
   api.github.com, measure that first, then do it from Deploy and the nightly task instead.
3. It keeps the last good release on disk (`/data/gate/toll-index/`) and keeps serving it when
   GitHub can't be reached or a release is broken.
4. **Append-only guard:** a new release whose `series/index.csv` changes or drops any row the
   served one has (same `basket, month, lane, truck, correction_of`) is refused and logged, and the
   old one stays. A correction is a new row, so it passes.

## R2 Pages

Site layout, every page in the 8 languages through the gate's i18n (7 translations for new text),
numbers in the page language, Lighthouse and axe as the other pages.

1. `/toll-index`
   - one sentence: what it is (legal truck tolls on fixed lanes, priced every month with the
     tariffs in force; only tariff changes move it);
   - the latest month: valuation date, `provisional until …` or `final`;
   - basket index per truck (large numbers), change on 1 and 12 months;
   - table lanes × trucks: EUR, index, CO2 part, change on 1 month;
   - one line chart per truck of the basket index since the first month (inline SVG, no library);
   - "What changed" = the latest entries of `changes.md`;
   - downloads (`index.csv`, `index.json`, `by_country.csv`, the release tarball), link to the
     GitHub release;
   - note: computed from public tariffs by fixed rules; not legal advice; no warranty.
2. `/toll-index/methodology`: `methodology.md` with the guides' renderer ("On this page" list).
3. `/toll-index/clauses`: `clauses/en.md`, `da.md`, `de.md` shown as published. **Not machine
   translated** (legal text): leave them out of i18n; every language's page shows all three.
4. `/toll-index/data/<path>`: the files of the release (`series/*`, `basket/*`, `usages/*`,
   `evidence/*`), `X-Robots-Tag: noindex`, right content types, cache 1 hour.
5. Sitemap (the three pages in every language), Announce checks `/toll-index` and
   `/toll-index/methodology`, IndexNow as usual. No menu item for now (carbon-cost copies the
   site header; adding one is his call later). Link it from the road freight guide.

## R3 Metering of carbon-cost's new endpoints

carbon-cost adds `POST /v1/carbon-cost/usage` (routes a trip like `POST /v1/carbon-cost`) and
`POST /v1/carbon-cost/usage/price` (no routing). Once its release with them is pinned: meter
`usage` as a trip (`tripCalcs`, the same body) and `usage/price` as 1, with tests; until then the
gate refuses them as now.

## R4 Handover

Update CLAUDE.md (where the data comes from, the guard, the pages).
