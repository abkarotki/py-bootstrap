# Compose bootstraps

A bootstrap can take the files and the params of others and add its own.

## Include

```python
# app/__init__.py
from py_bootstrap import params

DESCRIPTION = "A command line tool"
INCLUDES = ["../kit"]


class Params(params.Params):
    entry = params.Param("main", pattern=r"[a-z_]+", cli_help="the entry function")
```

```console
$ bootstrap describe ./app
app
A command line tool

required:
  --name  kebab or snake case (pattern: [a-z][a-z0-9]*([-_][a-z0-9]+)*)

optional:
  --entry    the entry function (pattern: [a-z_]+) (default: 'main')
  --license  SPDX id (pattern: [A-Za-z0-9.+-]+) (default: 'MIT')

files:
  LICENSE.txt
  README.md
  main.py
```

`name` and `license` come from the included `kit`; `entry` is `app`'s own.

- The files of the includes are the bootstrap's own. A file of the including
  bootstrap wins over an included one with the same path (here `README.md`).
  Two includes with the same path, and no file of the includer there, are an
  error naming the owners and the path; the includer settles it by owning the
  file. One file reached along two ways (a diamond) is not a clash.
- The params are composed: the own class first, then the class of each
  include in order, then the class of the domain. A conflict (two includes
  that disagree) is an error that names only those who take part.
- A **bootstrap of a domain** names its includes by id (`domain/name`); a
  **bootstrap by a path** may also name paths relative to its own directory
  (`../kit`). A package never reaches into the file tree of the user.
- A cycle, an include that is no bootstrap, and an include that lies inside
  (or contains) another bootstrap of the chain are errors.
- The `NEXT_STEPS` of the includes are told too: the bootstrap's own text
  first, then each include's in order, all rendered with the params of the
  whole build.
- The descriptor of an include is not copied. A template and a plain file
  that render to one name (`README.md` and `README.md.tmpl`) clash.

## Renaming a value of an includee

The values of an includee are the API of the bootstraps that include it: an
includer may name `@OLD@` in its own files. Renaming it at once breaks them
all, so rename in three steps:

1. Add the new name, and make sure a file of the includee reads it (a value
   that no file reads is reported by `test`).
2. Keep the old one and mark it with `deprecated=`, naming the replacement:

   ```python
   class Params(NameParams):
       module = Param(cli_help="the module")  # the new name
       package = Param(
           lambda p: p.module, deprecated="use @MODULE@"
       )  # the old one
   ```

   `@computed(deprecated="use @MODULE@")` does the same for a derived value.
3. Release the includee, then the includers, at their pace.

The old value is read, derived and checked as before. A deprecated value is
not reported as unused by `test`, and a build whose files name it logs a
warning (`@PACKAGE@ is deprecated: use @MODULE@`); `describe` and `--help`
mark it. Nothing fails because of it, and the tool never forces the end:
remove the old name when the community of the bootstrap is ready, and say so
in the release notes.

## Params of a domain

The module that the entry point of the domain names may hold a `Params` class
that is mixed into every bootstrap of the domain, so that what all of them
share (the Python version, the author) is written once. With
`mydomain = "my_package.bootstraps"` in `pyproject.toml` it is the module
`my_package.bootstraps`: a `Params` class and an `__all__` in its
`__init__.py` (the package, when the module is one) or in the module file:

```python
# my_package/bootstraps/__init__.py
from py_bootstrap import params


class Params(params.Params):
    author = params.Param(params.git_config("user.name"), cli_help="the author")


__all__ = ["library", "application"]   # the bootstraps that are offered
```

`__all__` is the list of the bootstraps the domain offers (`list` shows them);
a bootstrap that it does not name stays hidden but can still be included. A
bad `Params` or `__all__` breaks every bootstrap of the domain, and `list`
shows each as `BROKEN` with the reason.
