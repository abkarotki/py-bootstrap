# Generate a project

```console
$ bootstrap build [--dest DIR] [--force | --skip-existing] [--dry-run] <bootstrap> [<params>]
```

`<bootstrap>` is an id (`domain/name`, from an installed package) or a path
(`./dir`, `../dir`, `/dir`, `~/dir`).

## See the params of a bootstrap

```console
$ bootstrap build ./my-bootstrap --help
```

shows the description, the number of files and the options of that bootstrap:
the required ones marked, the optional ones with their help and pattern.

## Build

```console
$ bootstrap build --dest=demo-app ./my-bootstrap --name demo-app
```

Files are written to `--dest` (the current directory by default). If a target
file exists the build stops and lists the conflicts; `--force` overwrites them,
`--skip-existing` leaves them. A path that cannot be written (a file where a
directory goes, a directory where a file goes, a read-only destination) is an
error that names it; nothing is written when it is found before the build.
`--dry-run` only prints the paths.

`bootstrap -vv build ...` turns on the log of the tool.
