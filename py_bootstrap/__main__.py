"""The entry of the tool: `bootstrap` and `python -m py_bootstrap`."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from py_bootstrap.cli import (
    CLI_COMMAND_NAME,
    COMMANDS,
    build_parser,
    make_parser,
)
from py_bootstrap.discovery import load
from py_bootstrap.errors import BootstrapError
from py_bootstrap.log import configure, get_logger


def main(argv: Sequence[str] | None = None) -> int:
    """Run; return the exit code.

    0 on success. A `BootstrapError` prints its message to stderr and gives
    1. A usage error and `--help` are argparse's standard flow: it prints
    and raises `SystemExit` (2 and 0), which `main` does not intercept.

    The command is the entry of `COMMANDS` that the first phase of parsing
    found. One that `needs_reference` gets its target loaded and the line
    parsed again with the params of that target; the others parse the line
    once and get no target (`list`: it prints the listing and gives 0 even
    if entries are broken; `-v` adds an INFO line per domain).

    `build --dry-run` prints the files that would be written, one path per
    line, and writes nothing.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    root_ns = build_parser().parse_args(args)
    configure(root_ns.verbosity)
    name = getattr(root_ns, CLI_COMMAND_NAME)
    command = COMMANDS[name]
    try:
        if not command.needs_reference:
            return command.run(root_ns, None)
        bootstrap = load(root_ns.reference)
        get_logger().info("loaded %s", bootstrap.id)
        namespace = make_parser(bootstrap, name).parse_args(args)
        return command.run(namespace, bootstrap)
    except BootstrapError as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
