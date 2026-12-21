"""The command `export`: a bootstrap as it is, to change it."""

from __future__ import annotations

import argparse
from pathlib import Path

from py_bootstrap.bootstrap import Bootstrap
from py_bootstrap.cli.common import Command
from py_bootstrap.export import export_bootstrap


def prepare_cli_parser(
    export_parser: argparse.ArgumentParser, bootstrap: Bootstrap | None
) -> None:
    """The options of `export`: `--dest` (default `./<name>`), `--force`,
    `--dry-run` and the `<bootstrap>` reference. No params follow it: the
    same in both phases of parsing."""
    export_parser.add_argument(
        "--dest",
        type=Path,
        default=None,
        help="the directory to copy into (default: ./<name of the bootstrap>)",
    )
    export_parser.add_argument(
        "--force", action="store_true", help="overwrite the existing files"
    )
    export_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the files that would be written, write nothing",
    )
    export_parser.add_argument(
        "reference", metavar="<bootstrap>", help="an id or a path"
    )


def run(namespace: argparse.Namespace, bootstrap: Bootstrap | None) -> int:
    """Copy the bootstrap with `export_bootstrap`; print one path per line
    (the files written, or with `--dry-run` the ones that would be), return
    0. A `BootstrapError` goes to `main`."""
    assert bootstrap is not None, "export gets its target"
    for path in export_bootstrap(
        bootstrap,
        namespace.dest,
        force=namespace.force,
        dry_run=namespace.dry_run,
    ):
        print(path)
    return 0


COMMAND = Command(
    cli_help="copy a bootstrap as it is, to change it",
    prepare_cli_parser=prepare_cli_parser,
    run=run,
    needs_reference=True,
)
