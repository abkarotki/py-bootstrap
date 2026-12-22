# `export`

Copy a bootstrap as it is, to change it.

    bootstrap export [--dest DIR] [--force] [--dry-run] <bootstrap>

    bootstrap export examples/hello --dest=./my-bootstrap

Templates are not rendered and the descriptor `__init__.py` is copied, so the
copy is a bootstrap itself: `bootstrap build ./my-bootstrap --name demo`.
`--dest` is `./<name of the bootstrap>` by default; an existing file is an
error unless `--force`.

Try next: edit `my-bootstrap/__init__.py` and run `bootstrap test`.
