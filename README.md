# norse-catalog

Public ingredient taxonomy and recipe catalog for the Norse Mixology apps, published with
GitHub Pages and read by the apps from `https://catalog.norsemixology.app/v1/manifest.json`.

The domain is set under Settings > Pages, with a Cloudflare CNAME `catalog` →
`martinloesethjensen.github.io` ("DNS only", so GitHub can renew the certificate). Always use that
address: the old ones (`martinloeseth.dev/norse-catalog`, `martinloesethjensen.github.io`) are at
best redirects, and iOS blocks any redirect that goes through plain HTTP.

## Changing the catalog

1. Edit `generate.py`.
2. `make check` — the tests, then validates the catalog into `build/site` (never `site/`).
3. Commit `generate.py` (not `site/`), open a PR, merge.
4. The owner runs `make release`. It builds `site/`, signs the manifest with the key on their
   machine and opens a `catalog-release/<date>` PR. Merging that deploys to Pages. Apps pick it up
   on their next cold launch and apply it on the launch after that.

### Ids must stay

The apps keep a user's favourites, ratings, notes, photos and cabinet under catalog ids, so the
build fails if an id in any version `site/v1` still holds is missing from the new catalog.

- **Renaming a recipe** changes its id, because the id comes from the name. List it in `KEPT_IDS`
  in `generate.py` as `"New name": "<old id>"`; the failing build prints the old id.
- **Renaming a style, family or category:** change the display name and keep the slug.
- **Removing something on purpose:** add `{"id": "...", "reason": "..."}` to `retired.json`.

Between steps 3 and 4 the `check` job on `main` is red: merged but not released. See
[`docs/signing.md`](docs/signing.md) for the whole flow, first-time key setup and key rotation.

`make` lists every command. `make serve` serves a preview locally (signed, if you hold the
key), so the app repo can try it with `make catalog CATALOG_URL=http://localhost:8000`.

## Incident: bad content was published

Content that passes validation but is wrong (typo, bad recipe):

1. `git revert <bad commit>` on a branch, PR, merge, then `make release` and merge the release PR.
   If the bad commit added recipes or styles that were already released, list their ids in
   `retired.json`, or the build refuses to drop them.
2. The release publishes a new manifest (new `generatedAt`) pointing at the reverted content;
   clients replace the bad catalog on their next refresh.

Never delete files from `site/v1/` by hand — the build retains the last 3 versions so a
CDN-cached manifest never points at a missing file.

## Guarantees the apps rely on

- `manifest.json` schema is fixed for `/v1/`; breaking changes go to `/v2/`.
- Hashed files are immutable once published.
- A published id stays, unless `retired.json` says why it went.
- Everything published has passed `catalog/validate.py` and is signed by the owner's key.
