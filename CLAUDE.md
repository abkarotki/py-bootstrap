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

One test: `uv run python -m unittest tests.test_plan.<TestCase>.<test>`.
The wheel on one interpreter: `make wheel-test PYTHONS=3.14`.

The supported interpreters are listed in three places with nothing linking them: `PYTHONS` in
the Makefile, the classifiers in `pyproject.toml` and the `wheel` matrix in
`.github/workflows/ci.yml`. Change them together; the first is the default
(`.python-version`).

Line length differs by tool on purpose: black formats at 80, flake8 allows 88.

## Changelog fragments are mandatory

Every PR must add one file to `changelog.d/` named `<issue>.<type>.md`, or `+<slug>.<type>.md`
when there is no issue number (types: `added`/`changed`/`deprecated`/`removed`/`fixed`/`security`,
and `misc` for an internal change, which may be empty and never reaches `CHANGELOG.md`); how
an entry is written: `~/.claude/standards/changelog-entries.md`.
CI enforces this; `make cl-check` mirrors it. The version is in `pyproject.toml` alone;
`make release VERSION=X.Y.Z` sets it. A tag `vX.Y.Z` publishes (see the routine targets in the
section on flows).

## Architecture

`docs/concepts/architecture.md` is the short map; the accepted design with its rules and
contracts is `docs/design/bootstraps/README.md` (its `prototype/` is a model, never imported
by the package). Slices 1 to 5 and 7 of the 1.0 redesign are in: the core, `build`, `list`, `describe`, `export`,
composition (`INCLUDES`, the domain `Params` and `__all__`, `pin`) and `test`. The package ships one example
bootstrap, `examples/hello` (`py_bootstrap/examples/`, declared as an entry point), a
cheat sheet with a page per command; `tests/test_examples.py` keeps its pages in step with `COMMANDS`.

- `errors`: the `BootstrapError` family, no constructors: `args[0]` is the message, data in
  later args read by properties; picklable.
- `params`: `Param` (an option), `computed` (derived, lazy), `Params` (strict, or silent with
  `UNDEFINED` for diagnosis), `NameParams`, `git_config`, `pin` (the default `>=X.Y.Z,<X.(Y+1)`
  of an installed distribution). A pattern is a whole-value match
  (`re.fullmatch`) on every read of a given and of a default value. `deprecated="reason"` on
  either marks a value kept for includers: exempt from `diagnose`, warned by `make_plan` when named.
- `render`: `@NAME@` placeholders (`@@` is a literal `@`); only `*.tmpl` files are rendered;
  paths are rendered too; a `dot-` prefix of a name gives a dotfile.
- `bootstrap`: `Bootstrap` (with `next_steps` and `exclude`, the descriptor's `NEXT_STEPS` and `EXCLUDE`), `unmatched_excludes`, `SourceFile`, `collect_next_steps`, `compose_params` (nested: own class, `compose_params` of each
  include, then the domain class; a conflict or a raise of a foreign `Params` is broken, a conflict
  names only who takes part) and `collect_files` (the files of the includes, the includer
  wins, a clash is `IncludeError`; `with_descriptor` walks the bootstrap alone); `plan`: `make_plan` checks and
  renders everything before the first write (error order in the design, "Contracts of the
  core"), `apply_plan` writes, `describe`/`diagnose` report; `build`: the Python API.
- `describe`: `describe(reference)` and `describe_bootstrap(bootstrap)`, the dict of
  `plan.describe` plus `id` and `description` (the JSON of `bootstrap describe`).
- `export`: `export(reference, dest)` and `export_bootstrap(bootstrap, dest)`, a bootstrap
  copied as it is (descriptor included, no system files: `bootstrap.is_system_name`).
- `testing`: for the author of a domain (not re-exported by `py_bootstrap`): `check` and
  `check_bootstrap` (one line per problem: `diagnose` of the bootstrap and of each include,
  defaults against their patterns, a build into a temporary directory), `built` (a context
  manager) and `BootstrapContractMixin` (a `subTest` per bootstrap of `DOMAIN`, `PARAMS`).
- `log`: the one logger of the package, `get_logger()`, and `configure`, the
  stderr setup that `main` calls once; the other modules only write to it.
- `discovery`: domains are entry points of the group `py_bootstrap`; a bootstrap is a
  directory with an `__init__.py` holding `DESCRIPTION` and a `Params` class; an id is
  `domain/name`, a path begins with `./`, `../`, `/` or `~`. `list_bootstraps` is the one
  function that imports every domain; it loads each candidate as `load` does and reports
  what fails. `INCLUDES` are loaded with the target (`Bootstrap.includes`): ids only in a domain
  bootstrap, ids or paths relative to its directory in one by a path; a cycle is found by the
  resolved directory, an include inside or containing a bootstrap of the chain is refused, and
  a bootstrap is opened once per load (one `Params` class however many ways lead to it).
  `list` also composes the params and collects the files of each candidate: a clash is broken. The domain package gives `Params` (`domain_params`) and `__all__` (what
  is offered; a hidden bootstrap can still be included); a bad one breaks the whole domain.
- `cli/`: the CLI package, in layers; `__init__` only re-exports. `common`: `Command` (data)
  and a param as an option (`get_option_name`, `regexp_validator`, `read_params`). One module
  per command (`building`, `describing`, `listing`, `testing`: `prepare_cli_parser`, `run` and its `COMMAND`) on top
  of it. `parsers`: `COMMANDS`, the map of name to `Command` (a name lives only as a key of
  the map; a new command is a module and one entry), and the parsers: phase 1
  (`build_parser()`) reads the command and the reference (rest of the line is
  `argparse.REMAINDER`); phase 2 (`build_target_parser`) adds the params of the one loaded
  bootstrap as options. Building the parser imports no plugin; `build_parser()` is the
  `sphinx-argparse` hook of `docs/reference/cli.md`. `list` prints
  `format_listing(list_bootstraps(), output)` (`--output text|json`).
- `__main__`: `main` (the script `bootstrap` and `python -m py_bootstrap`) picks the command
  from `COMMANDS`, loads the target if it `needs_reference`; returns 0 or 1 and does not
  intercept argparse's exits.

Stdlib only: the zero runtime dependencies rule holds.

## Tests

`tests/test_<module>.py` mirrors the modules (`tests/cli/` the CLI package). Bootstrap fixtures are directories in
`tests/tst_bootstraps/` (some deliberately broken), domain fixtures are in
`tests/tst_domains/`, shared helpers in `tests/helpers.py`. Tests that write files create them
under a temporary directory and clean up. mypy relaxes several error codes for `tests.*`.

## Flows and agents (claude-kit >= 0.3.0)

Changes follow the flows of `~/.claude/flows/README.md` with the agents
`tester`, `coder`, `reviewer`, `servicer`. What a slice is written in comes
with its brief, the keys of `~/.claude/standards/` (here `python`, and
those of the other files it touches: `yaml`, `make`, `changelog`, ...); the
rules of this repository beyond them are in `.claude/standards/`
(`code.md`, `tests.md`, by role) and `.claude/agents-local/<agent>.md`. Of
this repository:

- One area, the root: every brief and every call of an agent says
  `Area: .`.
- The design of the 1.0 core lives in `docs/design/bootstraps/` (the
  flow `full`, a slice per command); a new public API is talked through in
  plan mode and the brief carries its decisions.
- The routine goes by the targets of the section "Routine" of the Makefile
  (`scripts/`): `make pr`, `make ci`, `make merged`, `make release`,
  `make tag`. A tag publishes to TestPyPI, then to PyPI after the approval of
  the environment `pypi` on GitHub: only on the user's approval of the tag.

## Rules

- Never commit, amend, push, open a pull request or tag on your own
  initiative: show the summary and the proposed message and wait for the
  approval of that commit. The user merges pull requests.
- Commits and pull requests: `~/.claude/standards/git.md`.

## Notes

- The `Makefile` is the source of truth for how the checks actually run.
- `docs/modules/` and `docs/build/` are generated; never edit them by hand.
