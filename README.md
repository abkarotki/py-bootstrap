# Bootstrapping of Python projects

[![PyPI](https://img.shields.io/pypi/v/ak-py-bootstrap.svg)](https://pypi.org/project/ak-py-bootstrap/)
[![Python](https://img.shields.io/pypi/pyversions/ak-py-bootstrap.svg)](https://pypi.org/project/ak-py-bootstrap/)
[![ci](https://github.com/abkarotki/py-bootstrap/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/abkarotki/py-bootstrap/actions/workflows/ci.yml)
[![coverage](https://codecov.io/gh/abkarotki/py-bootstrap/branch/main/graph/badge.svg)](https://codecov.io/gh/abkarotki/py-bootstrap)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](https://github.com/abkarotki/py-bootstrap/blob/main/LICENSE)
[![Documentation Status](https://app.readthedocs.org/projects/ak-py-bootstrap/badge/?version=stable)](https://ak-py-bootstrap.readthedocs.io/en/stable/)

<!-- Badge hrefs must be absolute: this README also renders on PyPI, where
     relative links 404. -->

`bootstrap` generates the skeleton of a Python project from a *bootstrap*:
a directory of files and templates that you, or a package, provide. The tool
ships one example bootstrap, `examples/hello`, and no presets: what a
project looks like is yours to decide. It has no runtime dependencies
(Python 3.13 or newer).

```bash
pip install ak-py-bootstrap
bootstrap list                                    # the bootstraps installed
bootstrap build --dest=cheatsheet examples/hello --name cheatsheet   # try the example
bootstrap describe ./my-bootstrap                 # what it asks for, what it writes
bootstrap test ./my-bootstrap --name demo-app     # check it against the contract
bootstrap build --dest=demo-app ./my-bootstrap --name demo-app
```

A bootstrap is a directory with an `__init__.py` (a `DESCRIPTION` and a
`Params` class); a file named `*.tmpl` is rendered (`@NAME@` is a
placeholder), the others are copied. It is found by an id (`domain/name`, from
an installed package) or by a path (`./dir`, `../dir`, `/dir`, `~/dir`).
Everything is checked before the first file is written.

Commands: `build`, `list`, `describe`, `export` (copy a bootstrap to change it)
and `test` (check one, or a whole domain from your own tests).

**Documentation:** <https://ak-py-bootstrap.readthedocs.io/> - the quickstart,
the how-to guides, the CLI and API reference.

# For developers

See [`docs/contributing.md`](docs/contributing.md): the environment, the
`make` targets (`make check` is what CI runs), the branching model and the
release flow. The accepted design with its rules is in
[`docs/design/bootstraps/README.md`](docs/design/bootstraps/README.md).
