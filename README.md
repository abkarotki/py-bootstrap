# Bootstrapping of Python projects
Provides functionality for generating skeletons for Python projects.

[![PyPI](https://img.shields.io/pypi/v/ak-py-bootstrap.svg)](https://pypi.org/project/ak-py-bootstrap/)
[![Python](https://img.shields.io/pypi/pyversions/ak-py-bootstrap.svg)](https://pypi.org/project/ak-py-bootstrap/)
[![ci](https://github.com/ABKorotky/py-bootstrap/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ABKorotky/py-bootstrap/actions/workflows/ci.yml)
[![coverage](https://codecov.io/gh/ABKorotky/py-bootstrap/branch/main/graph/badge.svg)](https://codecov.io/gh/ABKorotky/py-bootstrap)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](https://github.com/ABKorotky/py-bootstrap/blob/main/LICENSE)
[![Documentation Status](https://app.readthedocs.org/projects/ak-py-bootstrap/badge/?version=stable)](https://ak-py-bootstrap.readthedocs.io/en/stable/)

<!-- Badge hrefs must be absolute: this README also renders on PyPI, where
     relative links 404. -->

# For Consumers

## Installation
Create and activate a virtual environment if missed:
```bash
python3.13 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
```

Install the package:
```bash
pip install ak-py-bootstrap
```
During installing the package creates an entry-point `bootstrap`.

## Using

The tool ships no bootstraps of its own. A bootstrap is a directory of files
(a file named `*.tmpl` is rendered, `@NAME@` is a placeholder, `@@` a literal
`@`) with an `__init__.py` that holds a `DESCRIPTION` and a `Params` class.
It comes from an installed package (an id `domain/name`) or from a directory
(a path that begins with `./`, `../`, `/` or `~`).

### Getting help
```bash
bootstrap --help
bootstrap build --help
bootstrap build ./my-bootstrap --help   # the params of that bootstrap
```

### Finding the installed bootstraps
```bash
bootstrap list           # an id and a description per line
bootstrap list --output json    # a list of {"id", "description", "reason"}
```
A bootstrap that cannot be loaded is shown as `BROKEN: <reason>`; `list`
still exits with 0. From Python: `py_bootstrap.list_bootstraps()`.

### Seeing what a bootstrap asks for
```bash
bootstrap describe ./my-bootstrap                 # params and files
bootstrap describe ./my-bootstrap --output json   # the same, for a program
```
The required params, the optional ones with their defaults, and the files
that would be written. From Python: `py_bootstrap.describe("./my-bootstrap")`.

### Checking a bootstrap
```bash
bootstrap test ./my-bootstrap --name x   # a line per problem, or "<id>: ok"
```
It checks one bootstrap against the contract of the framework: no
placeholder that is not declared, no own param that no file uses, every
default matching its pattern, and a build into a temporary directory that
succeeds. The exit code is 1 on a problem. The same contract for a whole
domain is `py_bootstrap.testing.BootstrapContractMixin`:
```python
class TestIngots(BootstrapContractMixin, unittest.TestCase):
    DOMAIN = "ingots"
    PARAMS = {"ingots/entity": {"name": "order"}}  # required params, by id
```
From Python: `py_bootstrap.testing.check("./my-bootstrap", {"name": "x"})`.

### Starting a bootstrap of your own
```bash
bootstrap export <domain>/<name>              # copies it to ./<name>
bootstrap export <domain>/<name> --dest ./mine  # or where you want
bootstrap build ./mine --name x               # the copy is a bootstrap itself
```
The bootstrap is copied as it is: templates not rendered, the descriptor
`__init__.py` included. An existing file is an error, `--force` overwrites,
`--dry-run` only lists. From Python: `py_bootstrap.export("<domain>/<name>")`.

### Generating a skeleton
```bash
bootstrap build --dest=demo-app ./my-bootstrap --name=demo-app
```
`--dry-run` prints the paths without writing; an existing target file stops
the build unless `--force` (overwrite) or `--skip-existing` is given; a path
that cannot be written is an error naming it, found before the first write.
`-v` (info) and `-vv` (debug) turn on the log of the tool.

### Writing a bootstrap
```text
my-bootstrap
├── __init__.py          # DESCRIPTION = "..."; class Params(NameParams): ...
├── README.md.tmpl
├── dot-gitignore        # written as .gitignore
└── @PYTHON_NAME@/__init__.py.tmpl
```

### Shipping bootstraps in a package
Declare a domain in the `pyproject.toml` of your package:
```text
[project.entry-points.py_bootstrap]
<domain> = "<package_root>.py_bootstrap"
```
Every subdirectory of that package whose name matches `^[a-z]\w*$` and whose
`__init__.py` has a `DESCRIPTION` is the bootstrap `<domain>/<name>`.

More in the [documentation](https://ak-py-bootstrap.readthedocs.io/) and in
[`docs/design/bootstraps/README.md`](docs/design/bootstraps/README.md).

## For developers

### Cloning the project
Run the following commands:
```bash
git clone https://github.com/ABKorotky/py-bootstrap.git
cd py_bootstrap
```

### Prepare the environment for developing
Install [uv](https://docs.astral.sh/uv/) (>= 0.13.5); it provides the environment and the
interpreters. Then `make` lists the targets, and the first `uv run` of a target installs
what it needs. Dev tooling is declared as [PEP 735](https://peps.python.org/pep-0735/)
dependency groups in `pyproject.toml` (`dev`, `changelog`, `doc`). The tool has no runtime
dependencies.

### Using make in development
Development and release tasks run through `make`:
- `check`. Runs everything the CI runs: `lint`, `coverage`, `wheel-test`, `doc`, `cl-check`.
- `lint`. Checks the code style (`black`, `isort`, `flake8`) and the type annotations (`mypy`).
- `test`. Runs the unit tests on the working tree (quick). `coverage` runs them under coverage and fails below 95%.
- `wheel-test`. Builds the wheel and runs the unit tests on it, outside the checkout, once per interpreter in `PYTHONS` (`3.13 3.14 3.15`).
- `format`. Reformats code in the project using `black` and `isort` tools.
- `doc`. Generates project's documentation using `sphinx` tool; warnings are errors.
- `cl-preview VERSION=X.Y.Z`, `cl-check`, `cl-build VERSION=X.Y.Z`. Preview the changelog section, fail if the branch adds no news fragment, collate `changelog.d/` into `CHANGELOG.md`.
- `pr`, `ci`, `merged`, `release`, `tag`. The routine on GitHub: the pull request, the wait for its checks, the moves after a merge, a release branch, a release tag.
- `clean`. Removes build, test and doc artefacts.

Run `make` with no target for the full list.

### Development rules and agreements
Follow Python's principles [PEP 20 – The Zen of Python](https://peps.python.org/pep-0020/):
- Simple is better than complex.
- Explicit is better than implicit. And so on...

Follow ["SOLID"](https://en.wikipedia.org/wiki/SOLID) principles:
- Single responsibility principle.
- Open–closed principle.
- Liskov substitution principle.
- Interface segregation principle.
- Dependency inversion principle.

### Branching model
Based on "GitHub-Flow", extended by release branches on demand.

**Branches**
- `main` is the default stable branch; stable distributions are released from it.
- Develop on `<feature>` branches — commit count and messages there are not limited.
- Older lines live on `release/<major>.<minor>` branches, cut from that line's last tag. A release branch carries its own `CHANGELOG.md` and `changelog.d/`.

**Merging** — enforced by GitHub, not done by hand:
- The only enabled merge method is **squash**, so every PR lands as one commit; its title and body become the commit message.
- A ruleset on `main` and `release/*` requires a PR, **linear history**, resolved review threads and, once the `ci` jobs are named, their checks.

**Tags & releases**
- Tag per [PEP 440](https://peps.python.org/pep-0440/), `v`-prefixed: `vX.Y.Z`, `vX.Y.ZrcN`. Merging into `main` is an intention to release, so almost every commit on `main` is tagged.
- Cut a release the same way on `main` or a release branch (see [Releasing new distributions flow](#releasing-new-distributions-flow)). The `release` workflow accepts a `v*` tag whose version matches `pyproject.toml` and whose commit is on `main`.
- Tags on `main` must increase monotonically. Do **not** tag `v0.2.0 -> v0.2.1 -> v0.3.0 -> v0.2.2`; instead branch `release/0.2` from `v0.2.1`, fix there, and tag `v0.2.2`.
- Move fixes between lines with `cherry-pick` — e.g. cherry-pick the `v0.2.2` fix from `release/0.2` into `main` and ship it as `v0.3.2`.

Recap: history on `main` stays a straight line, with release branches forking off tag points.

### Releasing new distributions flow

The version lives in `pyproject.toml` alone, `CHANGELOG.md` is assembled by `towncrier`
from news fragments in `changelog.d/`, and publishing is done by the `release` GitHub
Actions workflow through PyPI Trusted Publishing: no tokens, no manual `twine`. Setup and
details: [`docs/releasing/`](docs/releasing/). Tags are `v`-prefixed (`v0.10.0`).

1. Create a `feature` branch from `main`.
2. Make the changes. Run `make format` and `make check` during development.
3. Add a news fragment under `changelog.d/` describing the change (see
   [`changelog.d/README.md`](changelog.d/README.md)); `make cl-check` mirrors
   what CI enforces on the PR.
4. Run `make doc` and examine the generated documentation.
5. Open the pull request (`make pr MSG=<message file>`) and merge it (squash).
6. Decide the version and cut the release:
   ```
   make cl-preview VERSION=0.10.0   # read the section the fragments will produce
   make release VERSION=0.10.0      # branch release-0.10.0: version set, CHANGELOG.md written
   make pr MSG=<message file>       # its pull request; merge it
   make tag VERSION=0.10.0          # tag v0.10.0 on the merge commit, pushed
   make ci REF=v0.10.0              # wait for the release workflow
   ```
   The workflow tests the wheel, publishes it to TestPyPI, tests that one, and
   publishes to PyPI after the approval of the `pypi` environment.
7. Validate in a fresh environment: `pip install ak-py-bootstrap`.
