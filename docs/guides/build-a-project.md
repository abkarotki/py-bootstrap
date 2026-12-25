# Build a project

```console
$ bootstrap build [--dest DIR] [--force | --skip-existing] [--dry-run] <bootstrap> [<params>]
```

`<bootstrap>` is an id (`domain/name`, from an installed package) or a path
(`./dir`, `../dir`, `/dir`, `~/dir`; the leading dot or slash is what makes it
a path).

## Find a bootstrap

```console
$ bootstrap list [--output text|json]
```

prints one line per installed bootstrap, its id and its description; one that
cannot be loaded shows `BROKEN: <reason>` instead, and `list` still exits with
0. `--output json` prints a list of `{"id", "description", "reason"}` (`reason`
is `null` for a good one). `list` is the one command that imports every
installed domain. In Python: `py_bootstrap.list_bootstraps()`.

## See what it asks for

```console
$ bootstrap describe ./hello
hello
A tiny Python package

required:
  --name  kebab or snake case (pattern: [a-z][a-z0-9]*([-_][a-z0-9]+)*)

optional:
  --license  SPDX id (pattern: [A-Za-z0-9.+-]+) (default: 'MIT')

files:
  .gitignore
  @PYTHON_NAME@/__init__.py
  README.md
```

The required params, the optional ones with their defaults and the files the
build would write (names are shown unrendered). `--output json` gives the same
for a program: `{"id", "description", "required", "optional", "files",
"next_steps"}`; a param that its author deprecated has its reason under
`deprecated` (`null` for the others) and ends its text line with
`(deprecated: <reason>)`. In Python: `py_bootstrap.describe("./hello")`.

`bootstrap build ./hello --help` shows the params as options of `build`.

## Build

```console
$ bootstrap build --dest=demo-app ./hello --name demo-app
```

Files are written to `--dest` (the current directory by default). A param is an
option named after it (`--license`, `--author-email`); its value must match its
pattern as a whole.

- **Preview.** `--dry-run` only prints the paths.
- **A target exists.** The build stops and lists the files that exist;
  `--force` overwrites them, `--skip-existing` keeps them and writes the
  others.
- **Nothing is written on an error.** An unknown placeholder, a missing or
  invalid param, a `@computed` that raises, a clash of files, a path that cannot
  be written (a file where a directory goes, a read-only destination) or one
  that leaves `--dest` is reported, naming it, before the first file.
- **Deprecated values.** A build whose files name a value that the author
  deprecated logs a `WARNING` with the reason (`-v` is not needed) and goes
  on; the plan keeps them in `Plan.warnings`.
- **Exit code.** 0, or 1 with the message on stderr.
- **Log.** `bootstrap -v build ...` logs a line per written file, `-vv` also
  the details (`--verbosity=N` is the same).

In Python:

```python
from pathlib import Path
from py_bootstrap import OnConflict, build

plan = build("./hello", Path("demo-app"), name="demo-app", on_conflict=OnConflict.ERROR)
```

`build` returns the plan that it applied; `dry_run=True` only returns it.
