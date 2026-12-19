# Changelog workflow (towncrier)

`CHANGELOG.md` is **generated**. You never edit it by hand except for the
preamble. Unreleased changes live as one-file-per-change *news fragments* in
[`changelog.d/`](../../changelog.d/), and `towncrier` folds them into a dated
`## [X.Y.Z]` section at release time.

Why: parallel PRs stop colliding on a shared `## [Unreleased]` block, and CI can
mechanically enforce "every change is documented".

## During development

Each PR that changes user-visible behaviour adds one file to `changelog.d/`:

```
changelog.d/<issue>.<type>.md
```

* `<issue>` - GitHub issue/PR number, or a `+slug` when there is none.
* `<type>` - `added` | `changed` | `deprecated` | `removed` | `fixed` | `security`.

The file body is the changelog line, past tense. See
[`changelog.d/README.md`](../../changelog.d/README.md) for examples.

Preview any time:

```
make cl-preview VERSION=0.10.0
```

`make cl-check` fails if no fragment was added. It is part of `make check`, and
the `ci` workflow runs the same target — the rule is identical locally and on
GitHub.

## At release time

`make cl-build VERSION=0.10.0` rewrites `CHANGELOG.md` - a new `## [0.10.0] - <today>`
section built from the fragments, inserted just after the
`<!-- towncrier release notes start -->` marker - and `git rm`s the consumed
fragments.

`make release VERSION=0.10.0` does this on the branch `release-0.10.0`, together with the
version in `pyproject.toml`; the pull request of that branch carries both. The full
release flow is in [configure-github-actions.md](configure-github-actions.md).

## Release candidates

Release candidates are not supported by the current flow: `make release` takes
`X.Y.Z` only.

## Notes

* Always pass `--version` explicitly. `towncrier` has no `package` configured, so
  it cannot infer the version (by design - the version is passed by `make release`).
* `changelog.d/README.md` is excluded via `ignore = ["README.md"]` in
  `pyproject.toml`.
