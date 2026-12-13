# norse-catalog

Public ingredient taxonomy and recipe catalog for the Norse Mixology apps, published with
GitHub Pages and read by the apps from `https://martinloeseth.dev/norse-catalog/v1/manifest.json`.

Use the `martinloeseth.dev` URL, not `martinloesethjensen.github.io`: the custom domain makes
the `github.io` address redirect to plain HTTP, which iOS App Transport Security blocks.

## Changing the catalog

1. Edit `generate.py`.
2. `make build` — validates and writes `site/v1/` (hashed files + `manifest.json`).
3. `make check` — the tests, then the stale-`site/` check CI runs.
4. Commit `generate.py` **and** `site/`, open a PR. CI fails if `site/` is stale or invalid.

`make` lists every command. `make serve` serves `site/` locally, so the app repo can try
an unpublished catalog with `make catalog CATALOG_URL=http://localhost:8000`.
5. Merge → the `publish` workflow deploys to Pages. Apps pick it up on their next cold launch
   and apply it on the launch after that.

## Incident: bad content was published

Content that passes validation but is wrong (typo, bad recipe):

1. `git revert <bad commit>` on a branch, run `make build`, commit `site/`, PR, merge.
2. The build publishes a new manifest (new `generatedAt`) pointing at the reverted content;
   clients replace the bad catalog on their next refresh.

Never delete files from `site/v1/` by hand — the build retains the last 3 versions so a
CDN-cached manifest never points at a missing file.

## Guarantees the apps rely on

- `manifest.json` schema is fixed for `/v1/`; breaking changes go to `/v2/`.
- Hashed files are immutable once published.
- Everything published has passed `catalog/validate.py`.
