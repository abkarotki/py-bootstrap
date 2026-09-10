# Generate a project

The `build` command generates a skeleton from a bootstrap:

```console
$ bootstrap build --help
usage: bootstrap build [-h] [--dest DESTINATION_DIR] {application,package,bootstrap} ...

options:
  --dest DESTINATION_DIR
                        Destination directory for generating. Current directory by default.
```

`--dest` is common to every bootstrap. Everything after the bootstrap name is that
bootstrap's own CLI — always check it with `--help` first.

## Application vs. package

Both produce a minimal project wired for `black`, `isort`, `flake8`, `mypy` and
`tox`, and both are driven by a `Makefile` with a `ci` workflow that runs the
same targets.

`application`
: A *final* project — nothing is built or published from it. `make` covers
  formatting, code style, type checks and tests with coverage, `tox` runs the
  suite on each supported interpreter, and that is all there is: no
  documentation, no changelog, no release automation, no package to install, and
  a `version` written by hand in `pyproject.toml`. The code lives in the root
  directory.

`package`
: An *intermediate* project — meant to be built and distributed. It is maintained
  the same way this project is: a `Makefile` drives formatting, code style, type
  checks, the documentation build, the `changelog.d/` news fragments and the
  release, while `tox` is left with one job — running the suite on every
  supported interpreter. It also ships a `ci` workflow that runs exactly those
  `make` targets, a Read the Docs configuration, an Apache-2.0 `LICENSE`, and
  `tools/` scripts that guard a release. Dev dependencies are
  [PEP 735](https://peps.python.org/pep-0735/) groups and the version is derived
  from git tags by `setuptools-scm`, so releasing edits no source file.

## Generate an application

```console
$ bootstrap build application --name=demo-app --description="The demo application"
```

Required options:

`--name`
: Name of the application. Must be a valid Python identifier once normalised
  (`demo-app` → `demo_app`). It names the project, not a package directory —
  an application's code sits in the root directory.

`--description`
: Short description, used in `pyproject.toml` and `README.md`.

Result:

```console
$ tree -L 2 -a --dirsfirst .
├── .github
│   └── workflows
│       └── ci.yml
├── tests
│   ├── __init__.py
│   └── test_canary.py
├── .gitignore
├── .pre-commit-config.yaml
├── Makefile
├── pyproject.toml
├── README.md
└── tox.ini
```

`make deps`, then `make check`.

## Generate a package

Same shape, using the `package` bootstrap — it additionally takes `--author`,
`--author-email` and an optional `--repo`:

```console
$ bootstrap build --dest=./demo-lib package \
    --name=demo-lib --description="The demo library" \
    --author="A Maintainer" --author-email=maintainer@example.com \
    --repo=https://github.com/example/demo-lib
```

Result:

```console
$ tree -L 2 -a --dirsfirst demo-lib
demo-lib
├── .github
│   └── workflows
│       └── ci.yml
├── changelog.d
│   ├── README.md
│   └── _template.md
├── demo_lib
│   └── __init__.py
├── docs
│   ├── conf.py
│   └── index.md
├── tests
│   ├── __init__.py
│   └── test_package.py
├── tools
│   ├── check_matrix.py
│   ├── check_no_diff.py
│   ├── check_version.py
│   └── smoke.py
├── .gitignore
├── .pre-commit-config.yaml
├── .readthedocs.yaml
├── AUTHORS.md
├── CHANGELOG.md
├── LICENSE
├── Makefile
├── README.md
├── pyproject.toml
└── tox.ini
```

`git init` it, commit, then `make deps` and `make check`.

## See also

- {doc}`../reference/cli` — the full, generated CLI reference.
- {doc}`../concepts/architecture` — what happens during generation.
