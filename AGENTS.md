# Working in this repo

`make` lists every command.

| Command | What it does |
|---|---|
| `make build` | Validate the catalog `generate.py` produces and write `site/v1/` |
| `make check` | What CI runs: the tests, then fail if `site/` is stale |
| `make test` | The unit tests |
| `make serve` | Serve `site/` on localhost:8000 for trying it in the app |

## Rules

1. **Edit `generate.py`, never `site/`.** Run `make build` and commit both. CI fails if `site/` is stale.
2. **Never delete files from `site/v1/` by hand.** The build keeps the last 3 versions so a cached
   manifest never points at a missing file.
3. **`/v1/` is a contract with shipped apps.** New fields must be additive and optional (old apps ignore
   unknown keys); a breaking change needs `/v2/`. New `unit` values must also be added to the app's
   `IngredientUnit` before the app can show them structured (older apps fall back to `amount`).
4. **Merging to `main` publishes** to GitHub Pages, and apps pick it up on their next launches.
