# Utility commands for the catalog. `make` lists them.
#
# Variables: PYTHON (default python3), PORT for `make serve` (default 8000).

PYTHON ?= python3
PORT   ?= 8000

.DEFAULT_GOAL := help
.PHONY: help test build check serve

help: ## List the commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  \033[1m%-8s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

test: ## Run the unit tests
	$(PYTHON) -m unittest discover -s tests -t . -v

build: ## Validate generate.py's catalog and write site/v1/ (hashed files + manifest.json)
	$(PYTHON) -m catalog.build

check: test build ## What CI runs: tests, then fail if site/ is stale after a build
	@if [ -n "$$(git status --porcelain -- site/)" ]; then \
	  git status --porcelain -- site/; \
	  echo "error: site/ is stale. Run 'make build' and commit site/." >&2; exit 1; fi

serve: ## Serve site/ locally (PORT=8000); test the app against it with: make catalog CATALOG_URL=http://localhost:8000
	$(PYTHON) -m http.server $(PORT) --directory site
