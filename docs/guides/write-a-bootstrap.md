# Write a bootstrap

A bootstrap is a directory:

```text
my-bootstrap
├── __init__.py            # the descriptor, not copied
├── README.md.tmpl
├── dot-gitignore
└── @PYTHON_NAME@
    └── __init__.py.tmpl
```

`__init__.py`:

```python
from py_bootstrap.params import NameParams

DESCRIPTION = "My skeleton"


class Params(NameParams):
    pass
```

- Files ending in `.tmpl` are rendered (`@NAME@` is a placeholder, `@@` a
  literal `@`) and written without the suffix. Other files are copied as bytes.
- Names are rendered too; a name beginning with `dot-` gets a leading dot.
- Only the execute bit of a file is kept: it is written as `0o755` if the
  source is executable, else `0o644`.
- A symlink to a file is copied as that file; a symlink to a directory (or a
  broken one) is an error naming its path.
- A `.git/` directory inside a bootstrap directory is copied like any other.
- Add your own options as `Param(...)` attributes, derived values as
  `@computed` methods.

## Try it

A path that begins with `./`, `../`, `/` or `~` is the bootstrap itself, no
install needed:

```console
$ bootstrap build --dry-run ./my-bootstrap --name demo-app
$ bootstrap build --dest=out ./my-bootstrap --name demo-app
```

`--dry-run` prints the paths that would be written. An unknown placeholder, a
missing param, a `@computed` that raises, or a destination outside `--dest`
(or with a NUL byte) is reported before anything is written.
