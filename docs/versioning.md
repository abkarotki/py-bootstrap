# Versioning and compatibility

## Scheme

`py-bootstrap` follows [Semantic Versioning](https://semver.org/) and
[PEP 440](https://peps.python.org/pep-0440/). The version is set in
`pyproject.toml` by `make release` and matches the git tag `vX.Y.Z` of the
release; there is no version constant in the source.

- `X.Y.Z`: a normal release.
- `X.Y.ZrcN`: a release candidate. Published to PyPI but ignored by `pip`
  unless you pass `--pre` or pin the exact version.

## Supported Python

Each release states its floor in `requires-python` (currently **>= 3.13**).
Dropping a Python version is a minor-version change.

## The public surface

From 1.0 the supported surface is:

- the `bootstrap` command: its commands, options, output formats (`--output
  json`) and exit codes ({doc}`reference/cli`);
- the contract of a bootstrap: the descriptor (`DESCRIPTION`, `Params`,
  `INCLUDES`), the placeholders and the layout of files;
- the entry-point group `py_bootstrap` (domains) for
  {doc}`plugins <guides/distribute-bootstraps-as-a-plugin>`;
- the names that `py_bootstrap` exports in `__all__` (`build`, `describe`,
  `export`, `list_bootstraps`, `Param`, `Params`, `pin`, `OnConflict`,
  `Listed`), the helpers of `py_bootstrap.params` (`computed`, `NameParams`,
  `git_config`, `UNDEFINED`), the errors of `py_bootstrap.errors`, and
  `py_bootstrap.testing`.

Anything else (the other modules, names with a leading underscore, the text of
error messages) is internal and may change without notice. Before 1.0 every
release may break.

## Changes

Every user-visible change is recorded in the {doc}`changelog`, assembled from
news fragments at release time.
