# py-bootstrap: code

How the code of py-bootstrap is written, beyond `~/.claude/standards/`
(`code.md`, `python/code.md`); the coder and the reviewer load it.

- The design is the contract: `docs/design/bootstraps/README.md` and its
  prototype are read first.
- A function is a verb. Dataclasses are data only; logic is in module
  functions. An error is built from the standard `*args` (message first),
  has no constructor of its own and reads its data back through
  properties, so it stays picklable.
- Placeholders are `@NAME@` (`@@` is a literal `@`), destination paths are
  rendered too, only `*.tmpl` is rendered, `dot-` makes a dotfile.
- Building the root parser loads no plugin.
- A bootstrap reference that begins with `./`, `../`, `/` or `~` is a path:
  the directory is the bootstrap itself, not an id and not a directory of
  bootstraps; the file system is never probed to tell an id from a path
  (`docs/design/bootstraps/README.md`, "For agents").
- Zero runtime dependencies, Python >= 3.13.
- Line length: black 80, flake8 88, on purpose.
- Docs of a change: the docs in `docs/` when behaviour changes, and
  `docs/concepts/architecture.md` when the structure changes.
  `docs/modules/` and `docs/build/` are generated: never edit them.
