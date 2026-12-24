# Rules of py-bootstrap for the tester

Adds to the agent `tester` of claude-kit (`~/.claude/agents/tester.md`),
which reads this file; how Python tests are written comes with the brief
(`~/.claude/standards/`).

- `tests/` mirrors the package layout: `py_bootstrap/<path>/<module>.py` is
  `tests/<path>/test_<module>.py`. The one exception is
  `tests/test_includes.py`: composition crosses `discovery`, `bootstrap` and
  `plan`, so it is a file of its own.
- The core is functions and data (`docs/design/bootstraps/README.md`):
  test a function of a module by calling it, a `Params` class by building
  it (strict and `silent=True`), the CLI through `main(argv)` and through
  `build_parser()` / `build_target_parser()`. Argparse's own exits
  (`--help`, a usage error) are `SystemExit`: `assertRaises(SystemExit)`.
- Fixtures of bootstraps are directories under `tests/tst_bootstraps/` (a
  `__init__.py` descriptor with `DESCRIPTION` and its files), referenced by
  path (`./`, `../`, `/`, `~`), so no entry point and no installed package
  is needed; fixtures of domains are under `tests/tst_domains/`. A test of
  the discovery patches `importlib.metadata.entry_points` where `discovery`
  looks it up. Deliberately broken bootstraps are fixtures too. Never use
  `docs/design/` as a fixture: the prototype and
  `docs/design/bootstraps/v1-dict-params/` are not the package.
- `git config` is fixed in a test of `git_config` or of a param that uses it:
  `GIT_CONFIG_GLOBAL` to a file of the test, `GIT_CONFIG_NOSYSTEM=1`, the
  working directory a temporary one.
- A test that writes files creates them in a temporary directory and
  removes it in `tearDown` (`addCleanup`), whatever the outcome.
- Building the root parser loads no plugin; a test asserts it
  (`build_parser()` with `entry_points` patched to fail).
- Targets: `make test`; one test
  `uv run python -m unittest tests.<path>.test_<module>.<Case>.<test>`.
  Coverage stays at or above 95%.
