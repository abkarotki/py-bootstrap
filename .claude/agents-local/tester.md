# Rules of py-bootstrap for the tester

Besides the rules of the Python libraries of the kit
(`~/.claude/templates/python/agents-local/tester.md`), kept here in full:

- Stdlib `unittest`, no pytest, no framework of fixtures. A test that
  awaits is a method of an `IsolatedAsyncioTestCase`; the rest may be a
  `TestCase`.
- Checks are methods (`self.assertEqual`, `self.assertRaises` as a context
  manager, ...), never a bare `assert`: it vanishes under `python -O`.
- The same check over several inputs: `with self.subTest(...)`.
- A mock only at the edge of the system, patched where it is looked up.
- Time, randomness and order are fixed or injected, or the test asserts what
  holds for every outcome.
- Tests are annotated enough for mypy; no `# type: ignore` without the
  reason beside it. Type parameters are named after what fills them, never
  `T`, `R`, `V`, `P`.
- `tests/` mirrors the package layout: `py_bootstrap/<path>/<module>.py` is
  `tests/<path>/test_<module>.py`. The one exception is
  `tests/test_includes.py`: composition crosses `discovery`, `bootstrap` and
  `plan`, so it is a file of its own.
- The 1.0 core is functions and data (`docs/design/bootstraps/README.md`):
  test a function of a module by calling it, a `Params` class by building
  it (strict and `silent=True`), the CLI through `main(argv)` and through
  `build_parser()` / `build_target_parser()`. Argparse's own exits
  (`--help`, a usage error) are `SystemExit`: `assertRaises(SystemExit)`.
  There are no `BaseOperation`, `set_*` or `__entry_point__` in 1.0; the
  0.x tests are removed with the 0.x core.
- Fixtures of bootstraps are directories under `tests/` (a `__init__.py`
  descriptor with `DESCRIPTION` and its files), referenced by path
  (`./`, `../`, `/`, `~`), so no entry point and no installed package is
  needed. A test of the discovery patches
  `importlib.metadata.entry_points` where `discovery` looks it up.
  Deliberately broken bootstraps are fixtures too. Never use
  `py_bootstrap/templates/` or `docs/design/` as a fixture; the prototype
  and `docs/design/bootstraps/v1-dict-params/` are not the package.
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
- The tests run on the built wheel outside the repository root (`make
  wheel-test`): import the package by name, read no file by a path from the
  repository; a fixture a test needs sits in `tests/`.
- A bootstrap reference that begins with `./`, `../`, `/` or `~` is a path:
  the directory is the bootstrap itself, not an id and not a directory of
  bootstraps (`docs/design/bootstraps/README.md`, "For agents"). Fixtures of
  bootstraps are such directories.
