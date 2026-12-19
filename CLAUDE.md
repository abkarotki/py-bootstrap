# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## File Size Rule

Applies to **every** `CLAUDE.md` in this repo — this file is always loaded, so the rule is stated
once here and never repeated in the per-directory files.

- Maximum limit: 200 rows/lines.
- Never add notes, logs, or explanations that push the file over this limit.
- Delete old or unused instructions before adding new ones.
- Don't duplicate info between CLAUDE.md files — document a thing in the directory that owns it and
  link to it from elsewhere.

## What this is

`ak-py-bootstrap` — a zero-runtime-dependency CLI (`bootstrap`) that generates Python
project skeletons from *bootstraps* (templates). Python >= 3.13 only. Package dir is
`py_bootstrap/`; distribution name is `ak-py-bootstrap`.

## Commands

Everything goes through `make` (run `make` alone for the target list); uv provides the
environments and interpreters (`.python-version` is 3.13).

```bash
make check         # what CI runs: lint, coverage, wheel-test, doc, cl-check
make lint          # black --check, isort --check, flake8, mypy
make test          # unittest on the working tree (quick; not in check)
make coverage      # the same under coverage; fails below 95%
make wheel-test    # unittest on the built wheel, PYTHONS="3.13 3.14 3.15"
make format        # isort, black
make doc           # apidoc, then Sphinx; warnings are errors
```

One test: `uv run python -m unittest tests.operations.test_build_bootstrap.DefaultBuildBootstrapOperationTestCase.test_run`.
The wheel on one interpreter: `make wheel-test PYTHONS=3.14`.

The supported interpreters are listed in three places with nothing linking them: `PYTHONS` in
the Makefile, the classifiers in `pyproject.toml` and the `wheel` matrix in
`.github/workflows/ci.yml`. Change them together; the first is the default
(`.python-version`).

Line length differs by tool on purpose: black formats at 80, flake8 allows 88.

## Changelog fragments are mandatory

Every PR must add one file to `changelog.d/` named `<issue>.<type>.md`, or `+<slug>.<type>.md`
when there is no issue number (types: `added`/`changed`/`deprecated`/`removed`/`fixed`/`security`,
and `misc` for an internal change, which may be empty and never reaches `CHANGELOG.md`).
CI enforces this; `make cl-check` mirrors it. The version is in `pyproject.toml` alone;
`make release VERSION=X.Y.Z` sets it. A tag `vX.Y.Z` publishes (see the routine targets in the
section on flows).

## Architecture

`docs/concepts/architecture.md` is the canonical description and is kept current — read it
before making structural changes. The essentials:

**Operation objects, not functions.** Every unit of work is a `BaseOperation` subclass with
a `run()`. CLI-facing ones (`BaseCliOperation`) additionally have a *classmethod*
`prepare_cli_parser(parser, prefix)` that registers argparse arguments, and receive their
parsed `Namespace` via `set_cli_namespace()`. Construction takes no arguments — collaborators
are injected through `set_*` methods before `run()`. Follow this shape for new operations.

**Two-phase CLI.** `py_bootstrap/scripts/bootstrap.py` builds the parser tree by walking
operation classes, then dispatches at `run()` time by reading the subcommand out of the
namespace. Because `build`/`export` add one sub-parser per discovered bootstrap, *building
the parser already imports every bootstrap's `__entry_point__`* — parser construction must
stay side-effect free. `build_parser()` in that module is the hook `sphinx-argparse` uses to
render `docs/reference/cli.md`.

**Discovery via entry points.** Bootstraps are found through the `py_bootstrap_templates`
setuptools entry-point group (`BaseBootstrapsOperation.find_bootstraps()`). Each contributing
package points at a `...py_bootstrap.templates` module exposing `ENABLED_TEMPLATES` — a list
of subdirectory names, each of which must contain `__entry_point__.py`. This project registers
its own built-ins the same way (`py_bootstrap/templates/__init__.py`), so built-in, registered
and third-party plugin bootstraps are indistinguishable to the tool. Import failures during
discovery are logged and skipped, never raised.

**A bootstrap's `__entry_point__.py`** must define module-level `DESCRIPTION` plus
`BuildOperation` and `ExportOperation` classes — `register` validates by string-searching the
file for those two names. Subclass `DefaultBuildBootstrapOperation` to get the standard
`--name`/`--description` options and the derived `python_name`/`upper_name`/`class_name`/`title`
placeholders; subclass `BaseBuildBootstrapOperation` directly for something bespoke. Override
`build_context()` and always `super()` into it.

**Files processors** (`py_bootstrap/files_processors/`) do the actual walking and writing.
`CopyFilesProcessor` copies verbatim (used by `export` and `register`);
`GenerateFilesProcessor` subclasses it and adds templating (used by `build`).

### Templating rules (easy to get wrong)

- Rendering is plain `str.format(**context)` — the context is a flat `str -> str` map. Literal
  braces in template content must be doubled.
- **Destination paths are rendered too**, not just file content. Hence a directory named
  `{python_name}/` in a bootstrap becomes a directory named after the project.
- A file is templated only if it ends in `.tmpl`; the suffix is stripped on output. To emit a
  file that itself ends in `.tmpl`, name it `*.tmpl.tmpl` (see `templates/bootstrap/`).
- `{empty}` renders to `""` and exists so template files can produce dotfiles:
  `{empty}.gitignore.tmpl` -> `.gitignore`. A bare `.gitignore` in the bootstrap dir would be
  swallowed by this repo's own tooling.
- `__entry_point__.py` is skipped by `build` but copied by `export`/`register`.

## Tests

`tests/` mirrors the package layout. Fixtures live in two places with different roles:
`tests/tst_templates/` is an importable package of bootstrap fixtures (including deliberately
broken ones: `test_missed_entry_point`, `test_wrong_entry_point`), while
`tests/tst-register-bootstrap-source/` is a non-importable directory used as a `register`
source. Tests exercise operations by constructing them and feeding a hand-built
`argparse.Namespace` rather than by going through the CLI; `tests/scripts/test_bootstrap.py`
is the exception that drives `main()` end to end. Tests that write files create them under
the CWD and clean up in `tearDown`.

mypy excludes `templates/` and `tst_templates/` (they contain intentionally invalid template
syntax) and relaxes several error codes for `tests.*`.

## Flows and agents (claude-kit >= 0.2.0)

Changes follow the flows of `~/.claude/flows/README.md` with the agents
`tester`, `coder`, `reviewer`, `servicer`; their rules for this repository
are in `.claude/agents-local/`. Of this repository:

- One area, the root: every brief and every call of an agent says
  `Area: .`.
- No design documents yet: `full` is not used until a design lives in
  `docs/design/`; a new public API is talked through in plan mode and the
  brief carries its decisions.
- The routine goes by the targets of the section "Routine" of the Makefile
  (`scripts/`): `make pr`, `make ci`, `make merged`, `make release`,
  `make tag`. A tag publishes to TestPyPI, then to PyPI after the approval of
  the environment `pypi` on GitHub: only on the user's approval of the tag.

## Rules

- Never commit, amend, push, open a pull request or tag on your own
  initiative: show the summary and the proposed message and wait for the
  approval of that commit. The user merges pull requests.
- Commits and pull requests: a short title of what was done, a blank line,
  then a body of a few sentences saying what was done, never empty (a
  squashed pull request takes it as its message); lines within 72 columns;
  no rationale.

## Notes

- The `Makefile` is the source of truth for how the checks actually run.
- `docs/modules/` and `docs/build/` are generated; never edit them by hand.
