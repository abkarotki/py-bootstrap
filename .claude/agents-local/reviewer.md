# Rules of py-bootstrap for the reviewer

- Rules of step 3: those of `.claude/agents-local/coder.md`, a missing
  changelog fragment, comments that tell what the code says,
  `docs/concepts/architecture.md` left stale by a structural change.
- Test rules of step 4 and of the mode of the tests:
  `.claude/agents-local/tester.md`; a test that leaves files behind, a test
  that goes through the CLI where an operation can be driven directly.
- Checks: `make cs`, `make ann`, `make test PY_ENV=py313`.
- A class of the change whose members are out of the order of `coder.md` is
  a finding (code that was not touched is not). Nothing in `make cs`
  checks it: the reviewer is the check.
