# Installation

`py-bootstrap` requires **Python 3.13 or newer**.

## From PyPI

```console
$ python3.13 -m venv .venv
$ source .venv/bin/activate
$ pip install --upgrade pip
$ pip install ak-py-bootstrap
```

Installing the package adds the `bootstrap` entry-point command.

## Pre-releases

Release candidates are published to PyPI but hidden from `pip` by default. Opt in
with `--pre`:

```console
$ pip install --pre ak-py-bootstrap
```

## Verify

```console
$ bootstrap --help
```

The tool ships one example, `examples/hello` (see `bootstrap list`); the
bootstraps that you use come from packages that
{doc}`provide them <guides/distribute-bootstraps-as-a-plugin>` or from a
directory you {doc}`write <guides/write-a-bootstrap>`.
