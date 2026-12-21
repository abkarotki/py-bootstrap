"""The CLI of `bootstrap`: a module per command, what they share (`common`)
and the parsers with the map of the commands (`parsers`)."""

from py_bootstrap.cli.common import CLI_COMMAND_NAME, Command
from py_bootstrap.cli.parsers import (
    COMMANDS,
    build_parser,
    build_target_parser,
    make_parser,
)

__all__ = [
    "CLI_COMMAND_NAME",
    "COMMANDS",
    "Command",
    "build_parser",
    "build_target_parser",
    "make_parser",
]
