# Utility commands for the catalog. `make` lists them.
#
# Variables: PYTHON (default python3), PORT for `make serve` (default 8000).

PYTHON ?= python3
PORT   ?= 8000

.DEFAULT_GOAL := help
.PHONY: help install-deps test check preview serve status verify release keygen

help: ## List the commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  \033[1m%-13s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install-deps: ## Install the Python dependencies (cryptography, for signing)
	$(PYTHON) -m pip install -r requirements.txt

# --- Working on the catalog ---------------------------------------------------

test: ## Run the unit tests
	$(PYTHON) -m unittest discover -s tests -t . -v

check: test preview ## What CI runs on a pull request: the tests, then validate generate.py's catalog

preview: ## Validate and build generate.py's catalog into build/site, leaving site/ untouched
	$(PYTHON) -m catalog.build --out build/site

serve: preview ## Serve the preview on localhost (PORT=8000), signed if you hold the key; in the app: make catalog CATALOG_URL=http://localhost:8000
	@$(PYTHON) -m catalog.sign sign --site build/site/v1 2>/dev/null \
	  || echo "note: not signed (no signing key here), so the app's 'make catalog' will refuse it"
	$(PYTHON) -m http.server $(PORT) --directory build/site

# --- Releasing (site/ is written only here) -----------------------------------

status: ## Is everything merged released? (site/ up to date with generate.py and signed)
	@$(PYTHON) -m catalog.build --check && $(PYTHON) -m catalog.sign verify

verify: ## Check site/v1/manifest.json.sig against keys/trusted.txt
	$(PYTHON) -m catalog.sign verify

release: ## Owner only: build, sign and open a catalog-release/<date> PR with everything merged since the last release
	scripts/release.sh

keygen: ## Owner only, once: make the signing key (see docs/signing.md)
	$(PYTHON) -m catalog.sign keygen
