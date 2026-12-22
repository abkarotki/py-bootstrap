# `build`

Build a bootstrap into a directory.

    bootstrap build [--dest DIR] [--force | --skip-existing] [--dry-run] <bootstrap> [<params>]

`<bootstrap>` is an id (`domain/name`) or a path (`./dir`, `../dir`, `/dir`,
`~/dir`). The params of the bootstrap are options after it.

    bootstrap build --dry-run examples/hello --name demo   # only the paths
    bootstrap build --dest=demo examples/hello --name demo

Everything is checked before the first file is written. An existing file is an
error unless `--force` (overwrite) or `--skip-existing` (keep) is given.

Try next: `bootstrap build examples/hello --help` shows the params as options.
