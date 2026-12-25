# Py Bootstrap Changelog

<!-- towncrier release notes start -->

## [0.14.0] - 2026-12-25
### Added
- Added `deprecated="<reason>"` to `Param(...)` and `@computed(deprecated=...)`: a value kept for the includers of a bootstrap. `test` no longer reports it as unused, a build whose files name it logs a warning (`Plan.warnings`), and `describe` and `--help` mark it (the key `"deprecated"` of each entry of `describe`).

## [0.13.0] - 2026-12-24
### Added
- A descriptor may hold `EXCLUDE`, a list of paths and globs of its files that a build does not take (the README of the bootstrap itself, for one). A file left out is not rendered, not described and not written; `export` still copies it, and `bootstrap test` reports a pattern that matches no file.
- A descriptor may hold `NEXT_STEPS`, a text for what is left to the author after a build. It is rendered with the params (`@NAME@`), told by `build` after the files are written (not under `--dry-run`), shown as written by `describe` (`next steps:` in the text form, `next_steps` in the JSON) and carried by `Plan.next_steps`; the texts of the includes follow the bootstrap's own.
- `describe` and `build --help` now say where a derived default comes from (`(default: git config user.name)`, or `derived` for a function) and why a param is required on this machine (`(required: git config user.name is not set)`). The JSON of `describe` gains `default_from` in `optional` and `reason` in `required`, and the error of a build that lacks such a param names the reason.

### Changed
- The id of a bootstrap shows the underscores of its package name as hyphens (`ingots/op-policy` for `op_policy`) in `list`, `describe` and every message; both spellings are read, in a target, in `INCLUDES`, in `__all__` of a domain and in `PARAMS` of `BootstrapContractMixin`. `export` names the default directory after the directory of the bootstrap.

### Fixed
- Ship `py.typed`, so that a strict mypy of a consumer accepts a subclass of `Params` and `BootstrapContractMixin`.
- `bootstrap list` shows a directory of a domain whose name is not a valid id (`python-library`) as broken, with the rule of the name, instead of leaving it out.

## [0.12.0] - 2026-12-23
### Added
- Added `bootstrap describe [--output text|json] <bootstrap>` and `py_bootstrap.describe()`, which show the params and the files of a bootstrap.
- Added `bootstrap export [--dest DIR] [--force] [--dry-run] <bootstrap>` and `py_bootstrap.export()`, which copy a bootstrap as it is, to change it. The files of an OS (`.DS_Store`, `Thumbs.db`, ...) are no longer part of a bootstrap, and loading a bootstrap no longer leaves a `__pycache__` beside it.
- Added `bootstrap list [--output text|json]` and `py_bootstrap.list_bootstraps()`, which show the installed bootstraps with their descriptions and, for a broken one, its reason.
- Added composition: `INCLUDES` in the descriptor of a bootstrap (ids, or paths for a bootstrap by a path), the `Params` and `__all__` of the package of a domain, and `py_bootstrap.params.pin`, the default that pins an installed distribution to its minor release.
- Added the `py_bootstrap.testing` API (`BootstrapContractMixin`, `check`, `check_bootstrap`, `built`) and the command `bootstrap test <bootstrap>`, which check a bootstrap against the contract of the framework.
- The package ships one example bootstrap, `examples/hello`: a cheat sheet with a page per command, to try the tool on and to copy with `bootstrap export`.

### Changed
- Rewrote the core for 1.0: a bootstrap is a directory with a `Params` class in its `__init__.py`, placeholders are `@NAME@`, and `bootstrap build` takes an id (`domain/name`) or a path, with `--dest`, `--force`, `--skip-existing`, `--dry-run` and `--verbosity`.

### Fixed
- A `@computed` or a default function that returns something that is not a string is now an error naming the param, not a traceback.

### Removed
- Removed the `register` command, the old forms of `list` and `export`, the `py_bootstrap_templates` entry-point group with `ENABLED_TEMPLATES`, the old operations and files processors, and the built-in `application`, `package` and `bootstrap` bootstraps.

## [0.11.0] - 2026-12-19
### Added
- Add the Claude Code project layer: `.claude/` settings and per-agent rules, and the flows and rules sections of `CLAUDE.md`.

### Changed
- The project builds with uv and `uv_build` and follows the claude-kit template: a static version in `pyproject.toml`, `make wheel-test` on the built wheel for Python 3.13, 3.14 and 3.15, the routine targets `release`, `pr`, `ci`, `merged` and `tag`, and a tag-driven `release` workflow (TestPyPI, then PyPI). tox, setuptools-scm and `tools/` are gone.

## [0.9.5] - 2026-09-07
### Changed
- Changed the README installation instructions to `pip install ak-py-bootstrap`. The package is now published on production PyPI, so the TestPyPI index URL is no longer needed.

## [0.9.4] - 2026-09-07
### Added
- Added `tools/check_matrix.py`, which fails when the supported-Python list drifts apart. The interpreters are declared three times with nothing linking them — `tox.ini` `env_list`, the `pyproject.toml` classifiers and the `ci.yml` test matrix — so adding a version in one place and forgetting the others used to pass silently. `make test` runs it before handing over to `tox`.
- Added a `CLAUDE.md` at the repository root describing the project for Claude Code: the `make`-driven command set, the mandatory `changelog.d/` news fragment, the operation-object and entry-point discovery architecture, the templating rules that are easy to get wrong (rendered destination paths, the `.tmpl` suffix, the `{empty}` dotfile placeholder), and the test fixture layout. It also sets a 200-line limit on every `CLAUDE.md` in the repository.
- Added coverage reporting to Codecov. The suite now writes `coverage.xml` alongside the existing terminal and HTML reports, and the `ci` workflow uploads it once per interpreter. The coverage gate itself is unchanged — `fail_under = 95` still fails `make test` locally and in CI, so the upload is reporting only and a Codecov outage cannot turn the build red.
- Declared support for Python 3.14 with a `Programming Language :: Python :: 3.14` classifier. The test suite already ran on `py314` through `tox`, but the package metadata advertised only 3.13.

### Changed
- Corrected the maintainer release docs after `release.yml` was removed. `docs/releasing/configure-github-actions.md` and `configure-pypi.md` described a release pipeline that no longer exists and listed `tools/` scripts that were never written; both now open with a "not implemented" admonition and read as a design record. The contributing guide documents the actual flow, which is `make release` from a clean checkout.
- Extended the code style and annotation checks to `tools/`. `make format`, `make cs` and `make ann` previously covered only `py_bootstrap/` and `tests/`, leaving the release and check scripts unchecked.
- Folded the separate `changelog` workflow into `.github/workflows/ci.yml` as another `make cl-check` leg, and dropped the `skip-changelog` label bypass. The `ci` workflow is now exactly `make check` split across parallel jobs, so a check either fails in both places or neither — `make check` also runs `doc`, which previously only ran on GitHub.
- Switched the default release index to the real PyPI. `make dist-upload` and `make release` now upload to `pypi` instead of `testpypi`; pass `PYPI=testpypi` to rehearse a release against the sandbox index.
- Upgraded the `ci` workflow to `actions/checkout@v7` and `actions/setup-python@v7`. The previous major versions target Node.js 20, which GitHub has deprecated, so every job emitted a warning and was silently forced onto Node.js 24.

### Fixed
- Corrected the Read the Docs setup guide on two settings that silently stop automatic builds: the project must use a **Connected repository** rather than a manually configured repository URL, which leaves it with no GitHub integration at all, so no push or tag event ever reaches Read the Docs; and the `.readthedocs.yaml` path field takes a path relative to the repository root, not a URL. Also clarified that a version being *Hidden* and being *Active* are independent settings.
- Fixed the `ci` GitHub Actions workflow, which invoked `tox` environments (`cs`, `ann`, `utc`, `doc`) that `tox.ini` does not define, so every run failed. The checks now go through `make`, matching how they are documented and run locally, and the suite runs once per supported interpreter with only that interpreter installed.

## [0.9.3] - 2026-09-06
### Added
- Added `docs/static/rtd-flyout.js`, which removes the "On Read the Docs" section (Project Home, Builds) from the Read the Docs flyout menu. Read the Docs offers no setting for this and the flyout exposes no CSS hooks, so it is done with a small script loaded through `html_js_files`.

### Changed
- Documented building the published documentation from release tags: `stable` as the default Read the Docs version, activating `v*` tag versions, and hiding `latest` so readers are offered documentation matching a released artefact. The README badge and link now point at `stable`.

## [0.9.2] - 2026-09-06
### Added
- Added `docs/releasing/configure-readthedocs.md`, a setup guide for hosting the documentation on Read the Docs: creating the project, verifying the first build, the version and automation-rule settings, pull request previews, and troubleshooting.
- Added a `make apidoc` target that regenerates the `docs/modules/` API stubs. `make doc` depends on it and Read the Docs calls it with `VENV=$READTHEDOCS_VIRTUALENV_PATH`, so the `sphinx-apidoc` flags are defined once instead of being duplicated in `.readthedocs.yaml`, and Read the Docs no longer needs a second virtualenv.

### Changed
- Changed the `towncrier` output template so generated `CHANGELOG.md` sections match the compact style of the hand-written history: no blank line after the version or category headings, one blank line between categories.

### Fixed
- Fixed the Read the Docs build: `.readthedocs.yaml` installed a `docs` dependency group, but the group in `pyproject.toml` is named `doc`. Every build failed at the `pre_build` step with `Dependency group 'docs' not found`.

## [0.9.1] - 2026-09-06
### Added
- Added GitHub Actions workflows: `ci` (style, types, tests and docs on every pull request), `changelog` (fails a pull request that adds no news fragment) and `release` (builds and publishes to PyPI through Trusted Publishing on a `v*` tag, then creates the GitHub Release).
- Added a `Makefile` as the task runner for development and release work. Targets install the PEP 735 dependency group they need on demand into a single virtualenv, so the toolchain is no longer duplicated per task. Run `make` for the full list.
- Added release tooling under `tools/`, driven by the `Makefile`: `check_version.py` rejects a version that is not PEP 440 or whose tag already exists locally or on the remote, `check_no_diff.py` refuses to release from a dirty working tree, and `smoke.py` installs the freshly built wheel into a throwaway virtualenv and exercises the console script. `make release VERSION=X.Y.Z` chains the tag, build and upload steps; `make dist-build` and `make dist-upload` are usable on their own.
- Adopted `towncrier` for changelog management. Document user-facing changes by adding a news fragment under `changelog.d/` (see `changelog.d/README.md`); the release flow collates them into `CHANGELOG.md`.

### Changed
- Project version is now derived from git tags via `setuptools-scm`. The hand-maintained `NAME`, `TITLE`, `DESCRIPTION`, `VERSION`, `PY_VERSION`, `AUTHOR` and `AUTHOR_EMAIL` constants were removed from `py_bootstrap/__init__.py`; consumers read `importlib.metadata` instead.
- Reduced `tox.ini` to the interpreter matrix (`py313`, `py314`) running the test suite. Every other task moved to the `Makefile`.
- Reworked the documentation: the Sphinx site is now MyST Markdown with installation, quickstart, guides, concepts and API reference sections, published on Read the Docs via `.readthedocs.yaml`. The hand-written `docs/modules/*.rst` stubs are generated by `sphinx-apidoc` at build time instead of being committed.

### Removed
- Removed `requirements.txt` and `requirements-dev.txt`. Dependencies are declared in `pyproject.toml` as PEP 735 dependency groups; install them with `pip install -e . --group dev` or `make deps`.

## [0.9.0] - 2025-11-02
### Changed
- Move `name` and `description` CLI arguments processing from `BaseBuildBootstrapOperation` to `DefaultBuildBootstrapOperation`. See `py_bootstrap/operations/build_bootstrap.py` file for details.

## [0.8.0] - 2025-09-13
### Added
- Add `tox.ini` to `application` bootstrap. See `py_bootstrap/templates/application/tox.ini` file for details.
- Add `tox.ini` to `package` bootstrap. See `py_bootstrap/templates/package/tox.ini` file for details.

### Changed
- `underscored_name` placeholder is replaced to `python_name` in all templates and corresponding builders. see `py_bootstrap/templates/` directory for details.

## [0.7.0] - 2025-06-24
### Changed
- Convert `templates` directory into a Python package. See `py_bootstrap/templates/__init__.py` file for details.
- Implement getting a list of bootstraps from setuptools plugins. See `py_bootstrap/operations/base.py` file for details.

## [0.6.1] - 2025-06-24
### Changed
- Refactor `README.md` files in `application`, `package`. See `py_bootastrap/templates/` directory for details.
- Refactor project's `README.md` file. See `README.md` for details.

## [0.6.0] - 2025-06-24
### Added
- Actualize `README.md` file. Prepare `Using` and `For Development` sections.
- Refactor implemented bootstraps for unification, fix small bugs and actualize help data. See `py_bootstrap/templates` directory for details.
- Implement `bootstrap` template for developing bootstraps from scratches. See `py_bootstrap/templates/bootstrap/` directory for details.
- Implement exporting bootstraps templates operation. See `py_bootstrap/operations/export_bootstrap.py` file for details.

## [0.5.0] - 2025-06-23
### Added
- Implement `FilesProcessors` functionality. See `py_bootstrap/files_processors/` directory for details.

### Changed
- Refactor operations functionality. See `py_bootstrap/operations/` directory for details.
- Rename `BaseOperationsDispatcher` to `BaseRecursiveOperationsContainer`, move it in a separated file. See `/py_bootstrap/base/operations/recursive_container.py` file for details.

## [0.4.0] - 2025-06-02
### Added
- Implement `RegisterBootstrapOperation` class for registering new customer's bootstraps. See `/py_bootstrap/operations/register_bootstrap.py` file for details.
- Prepare `template` bootstrap structure. See `/py_bootstrap/templates/template/` directory for details.

## [0.3.0] - 2025-06-01
### Added
- Prepare `application` bootstrap structure. See `/py_bootstrap/templates/application/` directory for details.

## [0.2.0] - 2025-06-01
### Added
- Prepare `package` bootstrap structure. See `/py_bootstrap/templates/package/` directory for details.
- Implement `BuildBootstrapOperation` class for generating a given bootstrap. See `/py_bootstrap/operations/build_bootstraps.py` file for details.
- Implement `ListBootstrapsOperation` class for printing enabled bootstraps. See `/py_bootstrap/operations/list_bootstraps.py` file for details.
- Implement the main script for running bootstrap operations. See `/py_bootstrap/scripts/bootstrap.py` file for details.
- Implement base functionality for operations. See `/py_bootstrap/base/operations.py` file for details.
- Implement the main CLI entrypoint. See `/py_bootstrap/cli_entrypoint.py` file for details.

## [0.1.0] - 2024-06-08
### Added
- Prepare a common skeleton based on tox automation.
