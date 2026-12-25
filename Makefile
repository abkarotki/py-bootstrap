SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help
.DELETE_ON_ERROR:

SRC := py_bootstrap tests
DOC_OUT := docs/build

PYTHONS ?= 3.13 3.14 3.15

AGAINST ?= origin/main

# Where `doc-serve` listens. The default is every interface, so the docs built
# on a headless dev server open in a browser elsewhere; DOC_HOST=127.0.0.1
# keeps them to this machine.
DOC_HOST ?= 0.0.0.0
DOC_PORT ?= 8000


##@ Checks

.PHONY: check
check: lint coverage wheel-test doc cl-check  ## Every check: lint, coverage, wheel-test, doc, cl-check

.PHONY: lint
lint:  ## black --check, isort --check, flake8, mypy
	uv run black --check --diff $(SRC)
	uv run isort --check-only --diff $(SRC)
	uv run flake8 $(SRC)
	uv run mypy $(SRC)

.PHONY: test
test:  ## unittest on the working tree (quick; `check` runs it under `coverage`)
	uv run python -m unittest discover -s tests -t .

.PHONY: coverage
coverage:  ## unittest on the working tree under coverage; fails below 99%
	uv run coverage run -m unittest discover -s tests -t .
	uv run coverage report

.PHONY: wheel-test
wheel-test: all  ## unittest on the built wheel, once per interpreter in PYTHONS
	@$(MAKE) --no-print-directory installed-test WHEEL="$$(echo dist/*.whl)"

# The tests of tests/ on WHEEL, outside the checkout, once per interpreter in
# PYTHONS: for `wheel-test` and for the release workflow, on the files it has
# just published.
.PHONY: installed-test
installed-test:
	@test -n "$(WHEEL)" || { echo "WHEEL=path/to.whl is required"; exit 1; }
	@for py in $(PYTHONS); do \
		echo "== $(notdir $(WHEEL)) on Python $$py"; \
		tmp=$$(mktemp -d); \
		trap 'rm -rf "$$tmp"' EXIT; \
		uv venv --quiet --python $$py "$$tmp/venv"; \
		uv pip install --quiet --python "$$tmp/venv/bin/python" "$(WHEEL)"; \
		cp -r tests "$$tmp/"; \
		(cd "$$tmp" && venv/bin/python -m unittest discover -s tests -t .); \
		rm -rf "$$tmp"; \
	done


##@ Code

.PHONY: format
format:  ## Format code with isort and black
	uv run isort $(SRC)
	uv run black $(SRC)


##@ Documentation

.PHONY: apidoc
apidoc:  ## Regenerate the API reference stubs in docs/modules/
	rm -rf docs/modules
	uv run --group doc sphinx-apidoc --separate --force --no-toc --module-first \
		--ext-viewcode --output-dir=docs/modules py_bootstrap

.PHONY: doc
doc: apidoc  ## Build the HTML documentation into docs/build/, warnings are errors
	rm -rf $(DOC_OUT)
	uv run --group doc sphinx-build -j 1 -b html -W --keep-going -q docs $(DOC_OUT)

.PHONY: doc-serve
doc-serve: doc  ## Build the documentation and serve it over HTTP [DOC_HOST=0.0.0.0 DOC_PORT=8000]
	@echo "Serving $(DOC_OUT) on http://$(DOC_HOST):$(DOC_PORT)/ (Ctrl+C to stop)"
	uv run python -m http.server $(DOC_PORT) --bind $(DOC_HOST) --directory $(DOC_OUT)


##@ Build

.PHONY: all
all:  ## Build the sdist and the wheel into dist/
	rm -rf dist
	uv build --quiet


##@ Changelog

.PHONY: cl-check
cl-check:  ## Fail if the branch adds no news fragment [AGAINST=origin/main]
	uv run --group changelog towncrier check --compare-with $(AGAINST)

.PHONY: cl-preview
cl-preview:  ## Preview the collated changelog [VERSION=X.Y.Z]
	uv run --group changelog towncrier build --draft --version $(or $(VERSION),UNRELEASED)

.PHONY: cl-build
cl-build:  ## Collate changelog.d/ into CHANGELOG.md (VERSION=X.Y.Z)
	@test -n "$(VERSION)" || { echo "VERSION=X.Y.Z is required"; exit 1; }
	uv run --group changelog towncrier build --version $(VERSION) --yes


##@ Routine (GitHub; the servicer's, see scripts/)

.PHONY: pr
pr:  ## Commit the index with MSG on BRANCH (when on main), check, push, open the PR
	@test -n "$(MSG)" || { echo "MSG=<message file> is required"; exit 1; }
	scripts/pr "$(MSG)" $(BRANCH)

.PHONY: ci
ci:  ## Wait for the checks of the branch's PR, or of the release run of REF=vX.Y.Z
	scripts/ci $(REF)

.PHONY: merged
merged:  ## Once the branch's PR is merged: main pulled, the branch deleted
	scripts/merged

.PHONY: release
release:  ## Branch release-VERSION from main: version set, changelog collated
	@test -n "$(VERSION)" || { echo "VERSION=X.Y.Z is required"; exit 1; }
	scripts/release $(VERSION)

.PHONY: tag
tag:  ## Tag vVERSION on the merged release (publishes: on approval only)
	@test -n "$(VERSION)" || { echo "VERSION=X.Y.Z is required"; exit 1; }
	scripts/tag $(VERSION)


##@ Housekeeping

.PHONY: clean
clean:  ## Remove build artefacts and caches (keeps the virtualenv)
	rm -rf build dist docs/modules $(DOC_OUT) .mypy_cache .coverage htmlcov
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +

.PHONY: help
help:  ## Show this help
	@echo "py-bootstrap - make targets:"
	@awk 'BEGIN {FS = ":.*## "} \
		/^##@ / {printf "\n%s\n", substr($$0, 5); next} \
		/^[a-z][a-zA-Z0-9_-]*:.*## / {printf "  %-12s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo
	@echo "Variables: PYTHONS, AGAINST, VERSION, MSG, BRANCH, REF, DOC_HOST, DOC_PORT"
