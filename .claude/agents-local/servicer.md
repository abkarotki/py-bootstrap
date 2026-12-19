# Rules of py-bootstrap for the servicer

- One area, the root.
- A release publishes to PyPI: only on the user's approval of that tag.
  Until the routine moves to the targets of the kit (`pr`, `ci`, `merged`,
  `release`, `tag`), the Makefile has none of them: stop and report.
