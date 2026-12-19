# Rules of py-bootstrap for the coder

Besides the rules of the Python libraries of the kit
(`~/.claude/templates/python/agents-local/coder.md`), kept here in full:

- Read `docs/concepts/architecture.md` before a structural change and keep
  it current in the same change.
- A unit of work is a `BaseOperation` subclass with `run()`; one with a CLI is
  a `BaseCliOperation` with a classmethod `prepare_cli_parser(parser, prefix)`
  and `set_cli_namespace()`. The constructor takes no arguments;
  collaborators come through `set_*` before `run()`.
- Building the argparse tree imports every bootstrap's `__entry_point__`:
  keep it free of side effects.
- A bootstrap's `__entry_point__.py` defines module-level `DESCRIPTION`,
  `BuildOperation` and `ExportOperation` (`register` searches the file for
  those names). `build_context()` always calls `super()`.
- Templating is `str.format(**context)` over a flat `str -> str` map:
  literal braces are doubled; destination paths are rendered too; only
  `*.tmpl` is templated (a file that itself ends in `.tmpl` is
  `*.tmpl.tmpl`); `{empty}` makes dotfiles. Import failures during discovery
  are logged and skipped, never raised.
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
