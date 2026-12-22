# Quickstart

This tries the example that comes with the tool, then makes a small bootstrap
of your own, looks at it, checks it and builds a project from it. It assumes `ak-py-bootstrap` is {doc}`installed <installation>`. The
`console` blocks are commands for a Unix shell; on Windows use the same
commands in PowerShell (`bootstrap ...` is the same everywhere).

## 1. Try the example

The tool ships one bootstrap, `examples/hello`, to try it on:

```console
$ bootstrap list
examples/hello  A cheat sheet of the bootstrap commands, a page per command
$ bootstrap build --dest=cheatsheet examples/hello --name cheatsheet
$ ls cheatsheet cheatsheet/commands
cheatsheet:
README.md  commands

cheatsheet/commands:
build.md  describe.md  export.md  list.md  test.md
```

A page per command, written by the command you have just used. Start from a
copy of it to make your own, or write one from scratch as below:

```console
$ bootstrap export examples/hello --dest=./my-bootstrap
```

## 2. Make a bootstrap

A bootstrap is a directory. Create `pkg/` with these four files (in an
editor, or however you like; the name of the last directory,
`@PYTHON_NAME@`, is literal):

`pkg/__init__.py`, the descriptor: what the bootstrap is and what it asks for

```python
from py_bootstrap.params import NameParams, Param, computed

DESCRIPTION = "A tiny Python package"


class Params(NameParams):
    license = Param("MIT", pattern=r"[A-Za-z0-9.+-]+", cli_help="SPDX id")

    @computed
    def import_line(self) -> str:
        return f"import {self.python_name}"
```

`pkg/README.md.tmpl`

```text
# @TITLE@

License: @LICENSE@. Use it with `@IMPORT_LINE@`.
```

`pkg/dot-gitignore`

```text
__pycache__/
```

`pkg/@PYTHON_NAME@/__init__.py.tmpl`

```text
"""@TITLE@."""
```

The tree is:

```text
pkg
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

## 3. See what it asks for

```console
$ bootstrap describe ./pkg
pkg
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

`bootstrap build ./pkg --help` shows the same params as options.

## 4. Check it

```console
$ bootstrap test ./pkg --name demo-app
pkg: ok
```

`test` finds a placeholder that is not declared, a param that no file uses, a
default that does not match its pattern, and builds into a temporary
directory. A problem is a line on stdout and the exit code 1.

## 5. Build

```console
$ bootstrap build --dry-run ./pkg --name demo-app
.gitignore
README.md
demo_app/__init__.py
$ bootstrap build --dest=demo-app ./pkg --name demo-app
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
