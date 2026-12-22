# `list`

List the installed bootstraps.

    bootstrap list [--output text|json]

    bootstrap list

One line per bootstrap: its id and its description. One that cannot be loaded
is shown as `BROKEN: <reason>`, and `list` still exits with 0. It is the one
command that imports every installed domain.

Try next: `bootstrap list` shows `examples/hello`, the bootstrap that made
this page.
