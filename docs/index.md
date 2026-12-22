# Py Bootstrap

`bootstrap` generates the skeleton of a Python project from a *bootstrap*: a
directory of files and templates that you, or a package, provide. It uses
nothing but the standard library, and it ships no presets, only one example
to try it on: what a project should look like is your choice (or your
team's), and the tool only makes it repeatable.

```console
$ pip install ak-py-bootstrap
$ bootstrap build --dest=demo-app ./my-bootstrap --name demo-app
```

What it does for you:

- **Checks before it writes.** An unknown placeholder, a missing or invalid
  param, a clash of files or a path that cannot be written is reported
  before the first file is created.
- **Composes.** A bootstrap can include others and add its own files and
  params to theirs.
- **Describes and tests itself.** `describe` tells what a bootstrap asks for
  and writes; `test` (and a mixin for your own test suite) checks it against
  the contract of the framework.
- **Plugs in.** A package offers a *domain* of bootstraps through an entry
  point; a directory is a bootstrap too.

## Where to go next

- {doc}`installation` and {doc}`quickstart`: running in five minutes.
- {doc}`guides/index`: recipes by task.
- {doc}`concepts/index`: how bootstraps, params and templates fit together.
- {doc}`reference/index`: the `bootstrap` CLI and the Python API.
- {doc}`contributing`, {doc}`versioning`, {doc}`changelog`.

```{toctree}
:hidden:
:caption: Getting started

installation
quickstart
```

```{toctree}
:hidden:
:caption: Guides

guides/index
```

```{toctree}
:hidden:
:caption: Concepts

concepts/index
```

```{toctree}
:hidden:
:caption: Reference

reference/index
```

```{toctree}
:hidden:
:caption: Project

contributing
versioning
changelog
authors
```
