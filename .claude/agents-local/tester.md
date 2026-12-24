# Rules of py-bootstrap for the tester

Adds to the agent `tester` of claude-kit (`~/.claude/agents/tester.md`),
which reads this file; how the tests are written is in the standards of
the brief and of the project (`.claude/standards/tests.md`).

- Targets: `make test`; one test
  `uv run python -m unittest tests.<path>.test_<module>.<Case>.<test>`.
