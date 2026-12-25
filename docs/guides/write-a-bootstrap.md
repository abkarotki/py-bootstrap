# Write a bootstrap

A bootstrap is a directory:

```text
hello
├── __init__.py            # the descriptor: DESCRIPTION and Params
├── README.md.tmpl
├── dot-gitignore
└── @PYTHON_NAME@
    └── __init__.py.tmpl
```

## The descriptor

```python
from py_bootstrap.params import NameParams, Param, computed

DESCRIPTION = "A tiny Python package"


class Params(NameParams):
    license = Param("MIT", pattern=r"[A-Za-z0-9.+-]+", cli_help="SPDX id")

    @computed
    def import_line(self) -> str:
        return f"import {self.python_name}"
```

`DESCRIPTION` is one line (more is allowed) shown by `list` and `describe`.
`Params` is a class that derives from `py_bootstrap.params.Params`. The
descriptor is not copied to the result (`export` copies it).

## Keep a file out of the result

A bootstrap often has a file that is about the bootstrap itself, its
`README.md` for one. `EXCLUDE` names the files that a build does not take:

```python
EXCLUDE = ["README.md", "docs"]
```

A pattern is a path or a glob (`*.md` at the root, `**/*.md` at any depth),
counted from the root of the bootstrap and written as the file is there
(`README.md.tmpl`, not `README.md`). A directory takes all under it. A file
left out is not rendered, not described and not written; `export` still
copies it, so the copy is the same bootstrap. It holds for the files of this
bootstrap only: an include has its own list. `bootstrap test` reports a
pattern that matches nothing.

## Say what is left to do

`NEXT_STEPS` is an optional string for what the author does after the build,
the things a skeleton cannot do (wire a unit into the project, run a command):

```python
NEXT_STEPS = """
Add @PYTHON_NAME@ to the units of the project, then run:

    make check
"""
```

It is rendered like a template: `@NAME@` is a param (one that only this text
uses is asked as well), `@@` is a literal `@`, and a placeholder that is not
declared fails the build before anything is written. `build` prints the text
after it has written the files, under `next steps:`; `--dry-run` prints
nothing of it. `describe` shows it as written.

## Files and templates

- A file named `*.tmpl` is rendered and written without the suffix; any other
  file is copied as bytes. A template must be UTF-8.
- `@NAME@` is a placeholder, `@@` a literal `@`. Braces are ordinary text, so
  Python, shell and JSON need no escaping.
- Names are rendered too (`@PYTHON_NAME@/` becomes `demo_app/`), and a name
  that begins with `dot-` gets a leading dot (`dot-gitignore` is
  `.gitignore`).
- Only the execute bit of a file is kept: `0o755` if the source is
  executable, else `0o644`.
- A symlink to a file is copied as that file; a symlink to a directory (or a
  broken one) is an error naming it. Files of an OS (`.DS_Store`,
  `Thumbs.db`, `._*`) and `__pycache__` are never part of a bootstrap.

A placeholder `@PYTHON_NAME@` reads the param `python_name`. A placeholder with
no such param is an error that names it.

## Params

An attribute of `Params` is a value that a placeholder can read:

`Param(default=None, *, pattern="", cli_help="", deprecated=None)`
: An option of the CLI and a keyword of `build`. With no default it is
  required. A default is a string, or a function of the params that returns
  one (`git_config("user.email")`, `pin("my-lib")`, or your own); a function
  that raises `MissingValueError` makes the param required (no `git config`
  set, the distribution is not installed) and its message is shown as the
  reason by `describe` and `--help`. `describe` and `--help` also say where a
  derived default comes from: `git config user.email` and `the installed
  version of my-lib` for those two, `derived` for your own function. The
  `pattern` is a regular expression that the **whole** value must match;
  `--help` and `describe` show it and the CLI refuses a value that does not
  match. `cli_help` is the line shown by `--help`. `deprecated="use @NEW@"` marks a name kept for the
  bootstraps that include this one: `check` does not call it unused, a
  build whose files name it logs a warning with the reason, and `describe`
  and `--help` mark it (see [Compose bootstraps](compose-bootstraps.md)).

`@computed`
: A method that derives a value from the other params. It is read lazily and
  must return a `str` (anything else is an error naming the param).
  `@computed(deprecated="use @NEW@")` marks it as kept for the includers,
  as for `Param`.

`NameParams`
: Brings `name` (kebab or snake case) and what is derived from it:
  `python_name`, `hyphen_name`, `upper_name`, `class_name`, `title`.

`git_config(key)`
: A default read from `git config KEY` of the current directory.

`pin(dist)`
: A default: the range of an installed distribution, `>=1.2.3,<1.3` for
  `1.2.3` (a bootstrap pins the version of the library it was written for).

Params of a bootstrap are static: a typo in a name is an error of the class,
not of a template at the end of a build.

## Start from a copy

```console
$ bootstrap export <domain>/<name> --dest ./mine
```

copies a bootstrap as it is: templates not rendered, the descriptor included,
nothing of the includes (they stay includes). An existing file is an error
(`--force` overwrites, `--dry-run` only lists); `--dest` is `./<name>` by
default. `bootstrap build ./mine ...` then builds the copy. In Python:
`py_bootstrap.export("<domain>/<name>")`.

## Try it

```console
$ bootstrap describe ./hello
$ bootstrap test ./hello --name demo-app
$ bootstrap build --dry-run ./hello --name demo-app
```

See {doc}`test-a-bootstrap` for what `test` checks.
