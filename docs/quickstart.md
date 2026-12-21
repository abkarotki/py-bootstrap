# Quickstart

This walks through generating a skeleton from a bootstrap in a directory. It
assumes `ak-py-bootstrap` is {doc}`installed <installation>`.

## 1. Make a bootstrap

```console
$ mkdir -p demo-bootstrap/@PYTHON_NAME@
$ cat > demo-bootstrap/__init__.py <<'EOF'
from py_bootstrap.params import NameParams

DESCRIPTION = "A demo skeleton"


class Params(NameParams):
    pass
EOF
$ echo "# @TITLE@" > demo-bootstrap/README.md.tmpl
$ touch demo-bootstrap/@PYTHON_NAME@/__init__.py
```

## 2. Inspect its options

```console
$ bootstrap build ./demo-bootstrap --help
```

## 3. Preview and generate

```console
$ bootstrap build --dry-run ./demo-bootstrap --name demo-app
$ bootstrap build --dest=demo-app ./demo-bootstrap --name demo-app
```

By default files are written to the current directory. Nothing is written when
a placeholder is unknown, a param is missing or invalid, or a target exists
(unless `--force` or `--skip-existing`).

## Next steps

- {doc}`guides/generate-a-project` — all the options of `build`, and
  `bootstrap list` for the installed bootstraps.
- {doc}`guides/write-a-bootstrap` — params and templates.
- {doc}`concepts/architecture` — how generation works under the hood.
