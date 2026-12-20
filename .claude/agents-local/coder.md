# Rules of py-bootstrap for the coder

Besides the rules of the Python libraries of the kit
(`~/.claude/templates/python/agents-local/coder.md`), kept here in full:

- Read `docs/design/bootstraps/README.md` and its prototype first: the
  design is the contract, the stubs under `py_bootstrap/` are its API. A
  function is a verb. Dataclasses are data only; logic is in module
  functions. An error is built from the standard `*args` (message first),
  has no constructor of its own and reads its data back through
  properties, so it stays picklable.
- The 0.x core (`operations/`, `files_processors/`, `scripts/`, the
  `BaseOperation` classes, `ENABLED_TEMPLATES`, `register`, `str.format`
  templating, the entry-point group `py_bootstrap_templates`) is removed in
  slice 1, with its tests and docs (`docs/concepts/architecture.md`,
  `docs/reference/cli.md`, `pyproject.toml` scripts and entry points).
- Placeholders are `@NAME@` (`@@` is a literal `@`), destination paths are
  rendered too, only `*.tmpl` is rendered, `dot-` makes a dotfile.
  Building the root parser loads no plugin.
- Zero runtime dependencies, Python >= 3.13.
- Docs of a change: a fragment in `changelog.d/` (see its README), the docs
  in `docs/` when behaviour changes. `docs/modules/` and `docs/build/` are
  generated: never edit them.
- Targets: `make format`, then `make check`. Line length: black 80, flake8
  88, on purpose.
- Class members, top to bottom: class attributes and slots; static methods;
  class methods (`__init_subclass__` among them, written with an explicit
  `@classmethod`); `__init__`; properties; the other special methods
  (`__repr__`, `__eq__`, ...); the instance methods. Within a group the
  public members come first, then the private ones; the overloads of one
  method stay together, directly above its implementation.
- Type parameters are named after what fills them (`ResultType`,
  `**ConstructorParams`), never `T`, `T1`, `R`, `V`, `P`.
- A bootstrap reference that begins with `./`, `../`, `/` or `~` is a path:
  the directory is the bootstrap itself, not an id and not a directory of
  bootstraps; the file system is never probed to tell an id from a path
  (`docs/design/bootstraps/README.md`, "For agents").
