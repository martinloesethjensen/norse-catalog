# Signed catalog releases

How the apps decide to trust the catalog, and how it gets published. This follows the
same pattern as the verb app's data releases: the owner signs once per batch, on their own
machine, and nothing else can publish.

## What the apps check

The iOS app fetches `v1/manifest.json` and `v1/manifest.json.sig`. It applies nothing unless:

- the `.sig` holds an Ed25519 signature over the manifest's exact bytes, by a key compiled into
  the app (`CatalogConfig.signingKeys` in norse-mixology);
- every file matches the SHA-256 the now-trusted manifest lists;
- `generatedAt` is newer than the catalog the app already has, and no more than 24 h ahead of the
  device clock.

The app's `make catalog` (`scripts/sync-catalog.sh`) runs the same signature check before it
updates the bundled copy.

Anyone who can push to this repo, or take over the Pages site or the domain, can change what is
served. Without the private key they can't sign it, so the apps reject it and keep what they have.

## Day to day

1. **A feature PR** edits `generate.py` (and its tests) only. `make check` runs the tests and
   validates the catalog in `build/site`; `make serve` lets you try it in the app. CI rejects a
   feature PR that touches `site/`.
2. **Merging** leaves `site/` behind `generate.py`. The `check` job on `main` turns red. That is the
   "merged but not released" signal. Nothing is deployed, and the apps keep the last release.
3. **To publish**, the owner runs `make release` (`scripts/release.sh`) on the machine with the key:
   - it branches `catalog-release/<date>` from `origin/main`;
   - it builds `site/`, signs `site/v1/manifest.json`, verifies the signature and commits;
   - it pushes and opens a pull request listing the catalog commits since the last release.

   CI checks that `site/` is up to date and signed. Merging deploys it: the `publish` workflow
   refuses to deploy a manifest that doesn't verify. If main is already released, `make release`
   does nothing.

`make status` answers "is everything merged released?".

## First-time setup (once)

Until this is done, the apps' refresh fails closed. They keep the catalog bundled at build time.

```
make install-deps        # pip install cryptography
make keygen
```

`make keygen` does four things:

- writes the private key to `~/.config/norse-catalog/signing.key` (mode 0600; override the path
  with `$NORSE_CATALOG_SIGNING_KEY`);
- appends the public key to `keys/trusted.txt`;
- prints the line for the app.

**Back the private key up offline** (password manager, encrypted drive) and never commit it. If it
is lost, the apps can only be re-keyed by shipping a new build.

Then:

1. Open a PR here with `keys/trusted.txt`, and merge it.
2. In norse-mixology, put the printed key in `CatalogConfig.signingKeys` (in
   `ios/NorseMixology/Catalog/CatalogLaunch.swift`), and merge that.
3. Run `make release` here, and merge the release PR. The first release signs the current catalog
   as it is.
4. In norse-mixology, `make catalog` now verifies and works again.

## Rotating the key

1. `NORSE_CATALOG_SIGNING_KEY=~/.config/norse-catalog/signing-2.key make keygen` makes the new key
   and adds it to `keys/trusted.txt`.
2. Add the new public key to `CatalogConfig.signingKeys` next to the old one, and ship that app
   build. Wait until most users have it.
3. Sign releases with the new key: set `$NORSE_CATALOG_SIGNING_KEY`, or move the file into place.
4. Later, remove the old key from both lists.

## What `keys/trusted.txt` is for

It catches mistakes on this side: signing with the wrong key, or deploying an unsigned manifest.
It isn't the real trust anchor, because a pull request could add a key to it. The list that
protects users is the one compiled into the apps.
