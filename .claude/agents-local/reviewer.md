# Rules of py-bootstrap for the reviewer

Adds to the agent `reviewer` of claude-kit (`~/.claude/agents/reviewer.md`),
which reads this file; the standards of code and tests come with the brief
(`~/.claude/standards/`).

- Rules of the code: also those of `.claude/agents-local/coder.md`;
  a finding: `docs/concepts/architecture.md` left stale by a structural
  change.
- Rules of the tests: also those of `.claude/agents-local/tester.md`;
  a finding: a test that leaves files behind, a test that goes through the
  CLI where an operation can be driven directly.
- Checks: `make lint`, `make coverage`.
