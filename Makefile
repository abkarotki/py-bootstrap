# Development maintaining entrypoint:
#
#   make              show the target list
#   make check        cs + ann + test + cl-check
#   make release VERSION=0.10.0

SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help
.DELETE_ON_ERROR:

# requires-python = ">=3.13"; `python3` is often older, so be explicit.
PYTHON ?= python3.13
VENV   ?= .venv
SMOKE_VENV ?= .venv-smoke
BIN    := $(VENV)/bin
PY     := $(BIN)/python
STAMPS := $(VENV)/.stamps

# Release: index alias from ~/.pypirc, and what dist-upload sends.
# Defaults to the real index - `PYPI=testpypi` for a rehearsal.
PYPI ?= pypi
DIST ?= dist/*

PKG := py_bootstrap
SRC := $(PKG) tests tools
DOC_OUT := docs/build

group = $(STAMPS)/group-$(1)


##@ Environment

$(PY):
	$(PYTHON) -m venv $(VENV)
	$(PY) -m pip install --quiet --upgrade pip

$(STAMPS)/group-%: pyproject.toml | $(PY)
	@mkdir -p $(@D)
	$(PY) -m pip install --quiet --group $*
	@touch $@

$(STAMPS)/editable: pyproject.toml | $(PY)
	@mkdir -p $(@D)
	$(PY) -m pip install --quiet --editable .
	@touch $@

.PHONY: deps
deps: $(call group,dev) $(STAMPS)/editable  ## Install every dev dependency into $(VENV)


##@ Code quality

.PHONY: format
format: $(call group,format)  ## Format code with isort and black
	$(BIN)/isort $(SRC)
	$(BIN)/black $(SRC)

.PHONY: cs
cs: $(call group,cs)  ## Check code style (isort, black, flake8)
	$(BIN)/isort --check-only --diff $(SRC)
	$(BIN)/black --check --diff $(SRC)
	$(BIN)/flake8 $(SRC)

.PHONY: ann
ann: $(call group,ann)  ## Check type annotations with mypy
	$(BIN)/mypy $(SRC)

.PHONY: test
test: $(call group,tox)  ## Check the supported-Python list, then run the suite on every supported interpreter
	$(PY) tools/check_matrix.py
	$(PY) -m tox $(if $(PY_ENV),-e $(PY_ENV),)

.PHONY: check
check: cs ann doc test cl-check  ## Run every check the `ci` workflow runs


##@ Documentation

.PHONY: apidoc
apidoc: $(call group,doc)  ## Regenerate the API reference stubs in docs/modules/
	rm -rf docs/modules
	$(BIN)/sphinx-apidoc --separate --force --no-toc --module-first --ext-viewcode \
		--output-dir=docs/modules $(PKG)

.PHONY: doc
doc: apidoc $(STAMPS)/editable  ## Build the HTML documentation
	rm -rf $(DOC_OUT)
	$(BIN)/sphinx-build -b html --keep-going docs $(DOC_OUT)


##@ Changelog

.PHONY: cl-check
cl-check: $(call group,changelog)  ## Fail if the branch adds no news fragment
	$(BIN)/towncrier check --compare-with $(if $(AGAINST),$(AGAINST),origin/main)

.PHONY: cl-preview
cl-preview: $(call group,changelog)  ## Preview the collated changelog [VERSION=X.Y.Z]
	$(BIN)/towncrier build --draft --version $(if $(VERSION),$(VERSION),UNRELEASED)


# Guard for the targets that take VERSION=X.Y.Z.
.PHONY: require-version
require-version:
	@test -n "$(VERSION)" || { \
		echo "VERSION is required, e.g. make $(MAKECMDGOALS) VERSION=0.10.0" >&2; \
		exit 1; \
	}

.PHONY: cl-build
cl-build: require-version $(call group,changelog)  ## Collate changelog.d/ into CHANGELOG.md (VERSION=X.Y.Z)
	$(BIN)/towncrier build --version $(VERSION) --yes


##@ Release

.PHONY: cut-tag
cut-tag: require-version $(call group,changelog)  ## Verify, write the CHANGELOG section, commit and tag (VERSION=X.Y.Z)
	$(PY) tools/check_version.py $(VERSION)
	$(PY) tools/check_no_diff.py
	$(BIN)/towncrier build --version $(VERSION) --yes
	git add CHANGELOG.md changelog.d
	git commit --message "Prepare $(VERSION) version"
	git tag v$(VERSION)

.PHONY: dist-build
dist-build: $(call group,dist)  ## Build the sdist and wheel into dist/ from a clean tree
	$(PY) tools/check_no_diff.py
	rm -rf dist
	$(PY) -m build
	rm -rf build

.PHONY: dist-check
dist-check:  ## Install the built wheel into a throwaway virtualenv and run tools/smoke.py
	@test "$$(ls -1 dist/*.whl 2>/dev/null | wc -l)" = 1 || { \
		echo "dist-check: expected exactly one wheel in dist/ - run make dist-build" >&2; \
		exit 1; \
	}
	rm -rf $(SMOKE_VENV)
	$(PYTHON) -m venv $(SMOKE_VENV)
	$(SMOKE_VENV)/bin/python -m pip install --quiet --upgrade pip
	$(SMOKE_VENV)/bin/python -m pip install --quiet dist/*.whl
	$(SMOKE_VENV)/bin/python tools/smoke.py
	rm -rf $(SMOKE_VENV)

.PHONY: dist-upload
dist-upload: $(call group,dist)  ## Upload DIST (default dist/*) to PYPI (default $(PYPI))
	$(BIN)/twine check --strict $(DIST)
	$(BIN)/twine upload --repository=$(PYPI) --verbose $(DIST)

# Prerequisites run left to right and stop at the first failure. Do not add -j.
.PHONY: release
release: cut-tag dist-build dist-check dist-upload  ## Cut the tag, build, check, upload (VERSION=X.Y.Z [PYPI=testpypi])


##@ Housekeeping

.PHONY: clean
clean:  ## Remove build, test and doc artefacts (keeps every virtualenv)
	rm -rf build dist docs/modules $(DOC_OUT) htmlcov .coverage coverage.xml .mypy_cache
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +

.PHONY: venvclean
venvclean: clean  ## Also remove the virtualenvs ($(VENV), $(SMOKE_VENV) and .tox/)
	rm -rf $(VENV) $(SMOKE_VENV) .tox

.PHONY: help
help:  ## Show this help
	@echo "py-bootstrap - make targets:"
	@awk 'BEGIN {FS = ":.*## "} \
		/^##@ / {printf "\n%s\n", substr($$0, 5); next} \
		/^[a-z][a-zA-Z0-9_-]*:.*## / {printf "  %-16s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo
	@echo "Variables: VERSION, MESSAGE, PYPI, DIST, AGAINST, PYTHON, VENV"
