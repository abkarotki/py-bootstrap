# Configure Read the Docs

The published documentation lives at
<https://ak-py-bootstrap.readthedocs.io/> and is built by
[Read the Docs](https://about.readthedocs.com/) from `.readthedocs.yaml` in the
repository root. Everything about *how* the build runs is in that file and under
version control; the web dashboard only holds the connection to GitHub and a
handful of project settings.

This is a one-time setup. Once it is done, every push to `main` rebuilds the
site and every pull request gets a preview build.

---

## 1. What is already in the repository

Nothing here needs changing - it is listed so you can recognize it on the
dashboard later.

`.readthedocs.yaml`

```yaml
version: 2

build:
  os: ubuntu-24.04
  tools:
    python: "3.13"
  jobs:
    pre_create_environment:
      - asdf plugin add uv
      - asdf install uv latest
      - asdf global uv latest
    create_environment:
      - uv venv "${READTHEDOCS_VIRTUALENV_PATH}"
    install:
      - UV_PROJECT_ENVIRONMENT="${READTHEDOCS_VIRTUALENV_PATH}" uv sync --frozen --no-default-groups --group doc
    pre_build:
      - $READTHEDOCS_VIRTUALENV_PATH/bin/sphinx-apidoc --separate --force --no-toc --module-first --ext-viewcode --output-dir docs/modules py_bootstrap

sphinx:
  configuration: docs/conf.py
  fail_on_warning: false

formats:
  - pdf
```

Three details matter, and each exists for a reason:

`create_environment` and `install` **use uv, as the project does.**
: uv builds the environment Read the Docs expects (`READTHEDOCS_VIRTUALENV_PATH`)
  and `uv sync --frozen` installs the project itself (autodoc imports
  `py_bootstrap`, and `importlib.metadata` reports the version) and the `doc`
  dependency group, exactly as `uv.lock` pins them. `--no-default-groups` leaves
  the dev tools out.

`pre_build` **regenerates `docs/modules/`.**
: It is gitignored and regenerated on every build. The flags are those of
  `make apidoc`; keep the two in step.

The version **comes from `pyproject.toml`.**
: There is no tag to fetch: `docs/conf.py` reads the version of the installed
  distribution, which is the one in `pyproject.toml`.

```{note}
Do **not** call `make doc` here. It runs `sphinx-build` into `docs/build/`,
which Read the Docs ignores - the `sphinx:` key makes Read the Docs run its own
`sphinx-build` into `$READTHEDOCS_OUTPUT/html`. You would build the site twice
and publish the second one.
```

---

## 2. Create the project

1. Sign in at <https://app.readthedocs.org/> with the **GitHub** account that
   owns `abkarotki/py-bootstrap`.
2. **Add project** → **Connect to GitHub** if this is your first project, and
   grant the Read the Docs app access to the repository. Grant it to that single
   repository rather than the whole account unless you plan to publish others.
3. Choose **Configure automatically** and pick `abkarotki/py-bootstrap` from the
   list, so the project ends up with a **Connected repository**.

   ```{danger}
   Do **not** use **Configure manually** / "Use manually configured repository
   URL". A manually configured repository has no integration with GitHub: Read
   the Docs receives no push or tag events, so nothing ever builds
   automatically and new tags are never discovered. Nothing appears under
   GitHub → Settings → Webhooks either, because manual configuration expects
   you to create and maintain that webhook yourself.

   If the repository is missing from the list, fix the connection rather than
   working around it - grant the Read the Docs GitHub App access to it under
   GitHub → Settings → Applications → Installed GitHub Apps → Read the Docs →
   Configure, then reload the page.

   To check an existing project: **Settings → Repository** must show a
   *Connected repository*, not a manually configured URL.
   ```
4. Set:
   * **Name**: `ak-py-bootstrap` - this becomes the subdomain, so it must match
     the `documentation` URL already declared in `pyproject.toml`
     (`https://ak-py-bootstrap.readthedocs.io/`). A different name gives a
     different domain and that link breaks.
   * **Default branch**: `main`. Leaving it blank makes Read the Docs fall back
     to the remote's `HEAD`; the dropdown only populates once the repository is
     properly connected.
   * **Path for .readthedocs.yaml**: leave **empty**. It takes a path relative
     to the repository root, not a URL - pasting a `https://github.com/...`
     link makes Read the Docs look for a file of that name inside the repo.
   * **Language**: English
5. **Create project.** The first build starts on its own.

```{note}
Read the Docs will *not* ask you for a Python version, a requirements file or a
Sphinx path. All of that comes from `.readthedocs.yaml`. If the dashboard offers
those fields, the config file was not detected - check that it sits in the
repository root and is named exactly `.readthedocs.yaml`.
```

---

## 3. Check the first build

Open **Builds** and read the log of the first run. It should show, in order:

| Stage | What you should see |
| --- | --- |
| Checkout | `git fetch --unshallow`, `git fetch --tags` |
| Install | `pip install .` resolving a real version, e.g. `ak-py-bootstrap-0.9.0` |
| Build | `make apidoc` (group install + `sphinx-apidoc`), then `sphinx-build` |

The give-away that the tag fetch worked is the version in the page header and
the sidebar: it must read the latest release (`0.9.0`), not something like
`0.1.dev1+g20fd0a7`.

Then open the site itself and confirm the API reference under **Reference** is
populated - if `sphinx-apidoc` had failed, those pages would be missing while
the build still reported success, because `fail_on_warning` is `false`.

---

## 4. Settings worth changing

On **Admin → Settings**:

* **Description** - short summary, shown in search results.
* **Repository URL** - should already be filled in.
* **Default version**: `stable`. See the next section for why this matters.

```{warning}
Do this **after** the initial import, not before. Tags up to `v0.9.0` predate
`.readthedocs.yaml`, and Read the Docs requires a config file - activating them
produces a failing build each. A new project imports every tag at once, so a
rule added first would fire on all of them.

Activate `v0.9.1` and later by hand under **Admin → Versions**. Automation rules
run when Read the Docs first sees a version, so adding the rule afterwards
affects only future tags, which all carry the config file.
```

On **Admin → Automation rules**, add one rule:

| Field | Value |
| --- | --- |
| Description | `Publish new release tags` |
| Match | `Custom match` |
| Custom match | `^v\d+\.\d+\.\d+$` |
| Version type | `Tag` |
| Action | `Activate version` |

Tags are `v`-prefixed (`v0.9.0`), and the pattern deliberately excludes
pre-releases like `v0.10.0rc1`, so release candidates do not become browsable
versions.

---

## 5. Versions

Read the Docs builds a separate copy of the site per active version:

* `latest` - tracks `main`. Always active. This is the development docs.
* `stable` - tracks the highest non-pre-release tag. Appears once you have
  activated at least one tag, and is what you want readers to land on.
* `vX.Y.Z` - individual releases, activated by the automation rule above.

Set **Default version** to `stable` so <https://ak-py-bootstrap.readthedocs.io/>
redirects to the released documentation rather than to unreleased `main`.
Leave **Default branch** as `main`. This is what makes a reader who installed
`ak-py-bootstrap` from PyPI land on documentation built from the matching tag.

`stable` only appears once at least one tag version is active, so activate a tag
before changing this setting.

Consider setting `latest` to **Hidden** under **Admin → Versions**. It still
builds and stays reachable by direct URL - useful for you and required for pull
request previews - but drops out of the version flyout and out of search
indexing, so consumers are not offered documentation for unreleased code.

```{note}
**Hidden and Active are separate switches.**

*Hidden* keeps a version building but removes it from the flyout and from search
indexing. *Inactive* stops it being built at all. To keep unreleased `main` docs
out of a reader's way while still building them, use Hidden **and** leave the
version Active.

Deactivating `latest` is also legitimate - tag discovery comes from the
repository connection, not from `latest` builds - but you then have no rendered
documentation for unreleased code, and no `latest` for pull request previews to
compare against.
```

Under **Admin → Versions**, deactivate old point releases when the list grows;
each active version is rebuilt and stored.

---

## 6. Pull request previews

**Admin → Settings → Build pull requests for this project.**

With it on, every PR gets its own temporary build and a link in the GitHub
checks. This is the cheapest way to catch a broken cross-reference or a MyST
directive that renders wrong, since `fail_on_warning` is off and a local
`make doc` only proves the build succeeded, not that the output reads correctly.

Preview builds are deleted when the PR closes.

---

## 7. Local equivalent

`make doc` runs the same steps Read the Docs runs, with warnings as errors:

```bash
make doc
```

It regenerates `docs/modules/` and writes `docs/build/`. Open
`docs/build/index.html`. The only difference from the hosted build is the PDF
format.

---

## Troubleshooting

**Version shows something unexpected**
: The version is the one in `pyproject.toml` of the built commit; `make release`
  sets it. Check that file on the commit that was built.

**`uv sync` fails with a lock error**
: `uv.lock` is out of step with `pyproject.toml`; run `uv lock` and commit it.

**API reference pages are empty**
: `sphinx-apidoc` failed but the build continued because `fail_on_warning` is
  `false`. Read the build log for the `pre_build` step. Set `fail_on_warning:
  true` once the Read the Docs build is warning-clean, so this fails loudly.

**Build succeeds, `stable` still shows an old release**
: The new tag was never activated. Check the automation rule matched it -
  `^v\d+\.\d+\.\d+$` intentionally skips `rcN` tags.
