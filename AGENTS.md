# Working in this repo

`make` lists every command.

| Command | What it does |
|---|---|
| `make check` | What CI runs on a pull request: the tests, then validate the catalog into `build/site` |
| `make test` | The unit tests |
| `make preview` / `make serve` | Build a preview into `build/site` / serve it on localhost:8000 |
| `make status` | Is everything merged released? (`site/` up to date and signed) |
| `make release` | **Owner only.** Build, sign and open the `catalog-release/<date>` PR |
| `make keygen` | **Owner only, once.** Make the signing key |

## Rules

1. **Edit `generate.py`, never `site/`.** `site/` is written only by `make release` on the owner's
   machine; CI rejects any other pull request that touches it. Never run `make release`,
   `make keygen` or `python3 -m catalog.sign sign` yourself. See `docs/signing.md`.
2. **A red `check` on `main` after a merge is expected**: merged but not released. Don't "fix" it by
   committing `site/`; the owner releases.
3. **Never delete files from `site/v1/` by hand.** The build keeps the last 3 versions so a cached
   manifest never points at a missing file.
4. **`/v1/` is a contract with shipped apps.** New fields must be additive and optional (old apps ignore
   unknown keys); a breaking change needs `/v2/`. New `unit` values must also be added to the app's
   `IngredientUnit` before the app can show them structured (older apps fall back to `amount`).
5. **Never lose a published id.** Users' data is filed under it. A renamed recipe goes in `KEPT_IDS`
   (`generate.py`); don't add to `retired.json` just to make the build pass (README, "Ids must stay").
