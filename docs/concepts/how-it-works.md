# How it works

## A bootstrap

A bootstrap is a directory. Its `__init__.py` is the **descriptor**: a
`DESCRIPTION` and a `Params` class (and, to compose, `INCLUDES`). Every other
file is content: copied as bytes, or, if it is named `*.tmpl`, rendered and
written without the suffix. The descriptor is not part of the result.

The tool ships one example (`examples/hello`) and no presets. The
bootstraps you use come from two places:

- a **path** (`./dir`, `../dir`, `/dir`, `~/dir`): a directory that you have;
- an **id** (`domain/name`): a bootstrap of a **domain**, which an installed
  package offers through an entry point of the group `py_bootstrap`.

## Placeholders

A placeholder is `@NAME@`; `@@` is a literal `@`. `@PYTHON_NAME@` reads the
param `python_name`. Braces and `$` are ordinary text, so Python, shell and
JSON files need no escaping. File and directory names are rendered too, and a
name that begins with `dot-` is written with a leading dot.

## Params

`Params` is a class, so the params of a bootstrap are known before any
file is read. An attribute is a `Param` (an option of the CLI and a keyword of
`build`, with a default, a pattern and a help line) or a `@computed` value
derived from the others. Everything that a placeholder can name is declared
there: an undeclared placeholder is an error of the bootstrap, found by `test`
and by every `build`, and a param that no file uses is found by `test` (a value marked
`deprecated=` is exempt: it is kept for the includers).

## Composition

`INCLUDES` takes the files and the params of other bootstraps; the package of a
domain may add a `Params` class that every bootstrap of the domain shares. The
own files and params win; a clash that nobody settles is an error that names
the owners. See {doc}`../guides/compose-bootstraps`.

## Checked first, then written

`build` loads the bootstrap, reads and validates the params, composes the files,
renders every path and every template and checks every target. Only if all of
that succeeded are the files written. So an error never leaves half a
project, and `--dry-run` shows exactly what a build would write.

## Many frontends, one core

The commands (`build`, `list`, `describe`, `export`, `test`) are thin: each is
a function of the Python API (`py_bootstrap.build`, `list_bootstraps`,
`describe`, `export`, `py_bootstrap.testing.check`) with a CLI layer on
top. The CLI reads in two phases: first the command and the bootstrap, then the
params of that one bootstrap as options, so `--help` of `build` shows what the
chosen bootstrap asks for and no plugin is imported until it is the target
(`list` is the one command that imports every domain).
