# Distribute bootstraps as a plugin

A package offers a **domain**: a set of bootstraps found by an id
`domain/name`.

## 1. Declare the domain

In `pyproject.toml` of your package:

```text
[project.entry-points.py_bootstrap]
<domain> = "<package_root>.py_bootstrap"
```

## 2. Lay out the bootstraps

```text
<package_root>
└── py_bootstrap
    ├── __init__.py
    └── <name>
        ├── __init__.py     # DESCRIPTION and Params
        └── ...             # the files
```

A directory is a bootstrap if its name matches `^[a-z]\w*$` and its
`__init__.py` has a `DESCRIPTION`. The name is a Python package name, so a
hyphen is not allowed (`python_library`, not `python-library`): a directory
whose `__init__.py` has a `DESCRIPTION` but whose name is not valid is shown
by `list` as `BROKEN` with the rule of the name. (A bootstrap by a path,
`./python-library`, has no such limit.)

## 3. Use it

```console
$ bootstrap build <domain>/<name> --help
```

To run the domain from any directory, before it is installed anywhere, give
the interpreter and the package (`bootstrap` needs Python 3.13 or newer, and
`uvx` may pick an older one):

```console
$ uvx --python 3.13 --from ak-py-bootstrap --with ./path/to/package \
    bootstrap list
```

To share params across the domain and to choose what is offered, see
{doc}`compose-bootstraps`; to test the domain from your own suite, see
{doc}`test-a-bootstrap`.

A plugin is imported only when it is the target (`bootstrap list` is the one
command that imports them all), so a broken one breaks its own commands only
and `list` shows it as `BROKEN` with the reason.
