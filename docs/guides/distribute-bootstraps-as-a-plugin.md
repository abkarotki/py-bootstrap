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
`__init__.py` has a `DESCRIPTION`.

## 3. Use it

```console
$ bootstrap build <domain>/<name> --help
```

To share params across the domain and to choose what is offered, see
{doc}`compose-bootstraps`; to test the domain from your own suite, see
{doc}`test-a-bootstrap`.

A plugin is imported only when it is the target (`bootstrap list` is the one
command that imports them all), so a broken one breaks its own commands only
and `list` shows it as `BROKEN` with the reason.
