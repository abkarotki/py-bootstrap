# Quickstart

This makes a small bootstrap, looks at it, checks it and builds a project from
it. It assumes `ak-py-bootstrap` is {doc}`installed <installation>`. The
`console` blocks are commands for a Unix shell; on Windows use the same
commands in PowerShell (`bootstrap ...` is the same everywhere).

## 1. Make a bootstrap

A bootstrap is a directory. Create `hello/` with these four files (in an
editor, or however you like; the name of the last directory,
`@PYTHON_NAME@`, is literal):

`hello/__init__.py`, the descriptor: what the bootstrap is and what it asks for

```python
from py_bootstrap.params import NameParams, Param, computed

DESCRIPTION = "A tiny Python package"


class Params(NameParams):
    license = Param("MIT", pattern=r"[A-Za-z0-9.+-]+", cli_help="SPDX id")

    @computed
    def import_line(self) -> str:
        return f"import {self.python_name}"
```

`hello/README.md.tmpl`

```text
# @TITLE@

License: @LICENSE@. Use it with `@IMPORT_LINE@`.
```

`hello/dot-gitignore`

```text
__pycache__/
```

`hello/@PYTHON_NAME@/__init__.py.tmpl`

```text
"""@TITLE@."""
```

The tree is:

```text
hello
├── __init__.py
├── README.md.tmpl
├── dot-gitignore
└── @PYTHON_NAME@
    └── __init__.py.tmpl
```

`NameParams` brings the param `name` and what is derived from it
(`python_name`, `title`, ...). The files named `*.tmpl` are templates: they are
rendered and written without the suffix. `dot-gitignore` is written as
`.gitignore`, and the name of the directory is rendered too.

## 2. See what it asks for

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

`bootstrap build ./hello --help` shows the same params as options.

## 3. Check it

```console
$ bootstrap test ./hello --name demo-app
hello: ok
```

`test` finds a placeholder that is not declared, a param that no file uses, a
default that does not match its pattern, and builds into a temporary
directory. A problem is a line on stdout and the exit code 1.

## 4. Build

```console
$ bootstrap build --dry-run ./hello --name demo-app
.gitignore
README.md
demo_app/__init__.py
$ bootstrap build --dest=demo-app ./hello --name demo-app
$ cat demo-app/README.md
# Demo App

License: MIT. Use it with `import demo_app`.
```

Nothing is written when a placeholder is unknown, a param is missing or
invalid, or a target file exists (`--force` overwrites, `--skip-existing`
leaves it).

## Next steps

- {doc}`guides/build-a-project`: all the options of `build`, `list` and
  `describe`.
- {doc}`guides/write-a-bootstrap`: files, params and computed values.
- {doc}`guides/compose-bootstraps`: build one bootstrap from others.
- {doc}`guides/test-a-bootstrap`: the contract and a test suite for a domain.
