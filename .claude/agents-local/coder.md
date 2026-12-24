# Rules of py-bootstrap for the coder

Adds to the agent `coder` of claude-kit (`~/.claude/agents/coder.md`),
which reads this file; how Python is written comes with the brief
(`~/.claude/standards/`).

- Read `docs/design/bootstraps/README.md` and its prototype first: the
  design is the contract. A function is a verb. Dataclasses are data only;
  logic is in module functions. An error is built from the standard
  `*args` (message first), has no constructor of its own and reads its data
  back through properties, so it stays picklable.
- Placeholders are `@NAME@` (`@@` is a literal `@`), destination paths are
  rendered too, only `*.tmpl` is rendered, `dot-` makes a dotfile.
  Building the root parser loads no plugin.
- Zero runtime dependencies, Python >= 3.13.
- Docs of a change: the docs in `docs/` when behaviour changes.
  `docs/modules/` and `docs/build/` are generated: never edit them.
- Targets: `make format`, then `make check`. Line length: black 80, flake8
  88, on purpose.
- A bootstrap reference that begins with `./`, `../`, `/` or `~` is a path:
  the directory is the bootstrap itself, not an id and not a directory of
  bootstraps; the file system is never probed to tell an id from a path
  (`docs/design/bootstraps/README.md`, "For agents").
