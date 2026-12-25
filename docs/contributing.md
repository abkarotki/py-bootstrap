# Contributing

## Set up

You need [uv](https://docs.astral.sh/uv/) (>= 0.13.5); it provides the
environment and the interpreters.

```console
$ git clone https://github.com/abkarotki/py-bootstrap.git
$ cd py-bootstrap
$ make
```

Dev tooling is declared as [PEP 735](https://peps.python.org/pep-0735/) dependency
groups in `pyproject.toml`: `dev` (the default), `changelog` and `doc`. There are no
runtime dependencies. `uv run` installs what a target needs on demand.

## make targets

Development and release tasks run through `make`; `make` on its own lists everything:

| Target | Purpose |
| --- | --- |
| `check` | every check CI runs: `lint` + `coverage` + `wheel-test` + `doc` + `cl-check` |
| `lint` | `black --check`, `isort --check`, `flake8`, `mypy` |
| `test` | the suite on the working tree (quick; `check` runs it under `coverage`) |
| `coverage` | the suite under coverage; fails below 99% |
| `wheel-test` | the suite on the built wheel, outside the checkout, once per interpreter in `PYTHONS` |
| `format` | reformat with `isort` + `black` |
| `doc` / `doc-serve` | build this documentation, warnings are errors / and serve it |
| `all` | build the sdist and the wheel into `dist/` |
| `cl-check` | fail if the branch adds no news fragment (CI runs this on PRs) |
| `cl-preview VERSION=X.Y.Z` | preview the collated changelog section |
| `cl-build VERSION=X.Y.Z` | collate `changelog.d/` fragments into `CHANGELOG.md` |
| `pr`, `ci`, `merged`, `release`, `tag` | the routine on GitHub, see [Releasing](#releasing) |
| `clean` | remove build artefacts and caches |

Useful variables: `PYTHONS` (interpreters of `wheel-test`, default `3.13 3.14 3.15`),
`AGAINST` (for `cl-check`), `VERSION`.

## Making a change

1. Branch from `main` (or a `release/<major>.<minor>` branch).
2. Implement, running `make format` and `make check` as you go.
3. Add a news fragment under `changelog.d/` (see `changelog.d/README.md`);
   `make cl-check` mirrors what CI enforces.
4. Open a PR against `main` (or the release branch); `make pr MSG=<message file>`
   commits the index, runs `make check`, pushes and opens it.

A ruleset on `main` and `release/*` allows only squash-merged pull requests, so one
commit per PR and linear history; the PR title and body become the commit message.
The `ci` workflow runs the same targets as `make check`.

The project follows [PEP 20](https://peps.python.org/pep-0020/) and
[SOLID](https://en.wikipedia.org/wiki/SOLID) principles, a GitHub-Flow branching
model with optional `release/<major>.<minor>` branches, linear history (squash
merges only), and monotonically increasing tags on `main`.

## Releasing

The version lives in `pyproject.toml` alone. A release is a pull request and a tag:

```console
$ make cl-preview VERSION=0.10.0   # read the section the fragments will produce
$ make release VERSION=0.10.0      # branch release-0.10.0: version set, changelog collated
$ make pr MSG=msg.txt              # the pull request of that branch; merge it
$ make tag VERSION=0.10.0          # tag v0.10.0 on the merge commit and push it
$ make ci REF=v0.10.0              # wait for the release workflow
```

The tag starts the `release` workflow: the wheel is built and tested on every
supported interpreter, published to TestPyPI, downloaded back and tested again, and
then published to PyPI after the approval of the `pypi` environment on GitHub.

Maintainer notes live in `docs/releasing/` (excluded from this site): the changelog
flow, GitHub, PyPI and Read the Docs setup.
