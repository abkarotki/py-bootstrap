# Rules of py-bootstrap for the servicer

Adds to the agent `servicer` of claude-kit (`~/.claude/agents/servicer.md`),
which reads this file; it never replaces it (a file `.claude/agents/servicer.md`
would).

- One area, the root.
- A release publishes to TestPyPI on the tag, then to PyPI after the
  approval of the environment `pypi` on GitHub: the user's.
- The version is in `pyproject.toml` alone (`make release` sets it).
