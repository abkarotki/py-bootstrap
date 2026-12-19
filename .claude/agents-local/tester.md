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
  `tests/<path>/test_<module>.py`.
- An operation is tested by constructing it and feeding a hand-built
  `argparse.Namespace` through `set_cli_namespace()`, collaborators through
  `set_*`; not through the CLI. Only `tests/scripts/test_bootstrap.py`
  drives `main()` end to end.
- Fixtures: `tests/tst_templates/` is an importable package of bootstraps
  (with the deliberately broken `test_missed_entry_point` and
  `test_wrong_entry_point`); `tests/tst-register-bootstrap-source/` is a
  non-importable `register` source. Do not edit `py_bootstrap/templates/` as
  a fixture.
- A test that writes files creates them under the CWD and removes them in
  `tearDown`, whatever the outcome.
- Building the parser imports every bootstrap: a test of the parser leaves
  no side effect behind.
- Targets: `make test`; one test
  `uv run python -m unittest tests.<path>.test_<module>.<Case>.<test>`.
  Coverage stays at or above 95%.
- The tests run on the built wheel outside the repository root (`make
  wheel-test`): import the package by name, read no file by a path from the
  repository; a fixture a test needs sits in `tests/`.
