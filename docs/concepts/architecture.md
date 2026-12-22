# Architecture

The accepted design, with its rules and decisions, is
[`docs/design/bootstraps/README.md`](https://github.com/ABKorotky/py-bootstrap/blob/main/docs/design/bootstraps/README.md).
This page is the short map of the code.

## Bootstraps

A **bootstrap** is a directory:

- `__init__.py` is its descriptor: a `DESCRIPTION` and a `Params` class. It
  is not copied to the result (`export` copies it);
- every other file, save the files of an OS, is content: copied as bytes,
  or, if named `*.tmpl`, rendered and written without the suffix.

A bootstrap may include others (`INCLUDES` in the descriptor, ids
`domain/name`; a bootstrap by a path may also name paths relative to its
directory): their files and params are its own, and its own files win. The
package of a domain may hold a `Params` class, mixed into every bootstrap of
the domain, and an `__all__`, the list of the bootstraps it offers (the others
can only be included). `list` composes each bootstrap too, so a conflict of
params, a clash of files or a symlink to a directory shows as broken. The
params are built recursively: the own class, the composed class of each
include in order, then the domain class, so an include keeps what it overrides.

The tool ships no bootstraps of its own: they come from installed packages
(domains) or from a directory given by a path.

## Placeholders

A placeholder is `@NAME@`; `@@` is a literal `@`. Braces are ordinary text.
File and directory names are rendered too, and a name that begins with
`dot-` is written with a leading dot (`dot-gitignore` is `.gitignore`).

## Params

The params of a bootstrap are a `Params` class. An attribute is either a
`Param` (an option of the CLI and of `build(...)`, with a pattern, a default
and a help) or a `@computed` value derived from the others. A placeholder
`@PYTHON_NAME@` reads the param `python_name`. A value must match the
pattern as a whole.

## Modules

`errors`
: The `BootstrapError` family. Messages are in `args[0]`, data in properties.

`params`
: `Param`, `computed`, `Params` (strict, and silent for diagnosis),
  `NameParams`, `git_config`, `pin`.

`render`
: Scanning and rendering of `@NAME@`, of file contents and of paths.

`bootstrap`
: The `Bootstrap` and `SourceFile` records, composing the params of a
  bootstrap with its includes and its domain, collecting files (the files of
  the includes too).

`plan`
: `make_plan` checks everything and renders everything before the first
  write; `apply_plan` writes; `describe` and `diagnose` report on a bootstrap.

`discovery`
: Finds domains through the entry-point group `py_bootstrap` and loads a
  bootstrap by an id (`domain/name`) or by a path, with its includes and
  the `Params` and `__all__` of its domain; `list_bootstraps` imports every
  domain and reports what fails.

`build`
: The Python API: load, plan, write.

`describe`
: The Python API: what a bootstrap asks for, as a dict (`describe`); the
  CLI command `describe` prints it as text or JSON.

`export`
: The Python API: a bootstrap copied as it is, to change it (`export`);
  files of an OS (`.DS_Store`, `Thumbs.db`) are never part of a bootstrap.

`testing`
: For the author of a domain: `BootstrapContractMixin` (one `subTest` per
  bootstrap of a domain), `check` and `check_bootstrap` (the contract of one
  bootstrap, a line per problem) and `built` (a build in a temporary
  directory). Not re-exported from `py_bootstrap`; the CLI command `test`
  is the same contract for one bootstrap.

`cli`
: The two-phase command line: the first phase reads the command and the
  reference, the second loads that one bootstrap and adds its params as
  options. Building the parser imports no plugin. One module per command
  and the map `COMMANDS` that the parsers and `main` both go through.
  `list` is the one command that imports every domain and bootstrap: it
  prints them with `--output text` or `json`, a broken one with its reason;
  `describe` prints the params and the files of one bootstrap (`--output
  text|json`); `export` copies one bootstrap to `--dest` and prints the
  files; `test` checks one bootstrap against the contract (a line per
  problem on stdout and exit 1, or `<id>: ok`).

`__main__`
: `main`, the entry of the script `bootstrap` and of
  `python -m py_bootstrap`.

See {doc}`../guides/distribute-bootstraps-as-a-plugin`.
