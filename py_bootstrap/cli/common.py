"""What the commands and the parsers of the CLI share: the data of a command
and the params of a bootstrap as options of the command line (the names, the
validation of a value, the way back from a parsed line to `given`).

No module of the package is imported but `bootstrap` and `params`, so the
commands and the parsers both use it.
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from py_bootstrap.bootstrap import Bootstrap
from py_bootstrap.params import Param

CLI_COMMAND_NAME = "_command"


@dataclass(frozen=True)
class Command:
    """A command of the CLI, as data.

    `prepare_cli_parser(parser, bootstrap)` fills the sub-parser of the command;
    `bootstrap` is `None` in the first phase of parsing, and the loaded
    target in the second. `run(namespace, bootstrap)` returns the exit code;
    it gets the loaded target if `needs_reference`, else `None`.
    """

    cli_help: str
    prepare_cli_parser: Callable[
        [argparse.ArgumentParser, Bootstrap | None], None
    ]
    run: Callable[[argparse.Namespace, Bootstrap | None], int]
    needs_reference: bool = False
    cli_formatter_cls: type[argparse.HelpFormatter] = argparse.HelpFormatter


def get_option_name(name: str) -> str:
    """The CLI option of a param name: `author_email` is `--author-email`."""
    return "--" + name.replace("_", "-")


def next_steps_lines(texts: Sequence[str]) -> list[str]:
    """The block of `NEXT_STEPS`: the line `next steps:`, then the texts
    indented by two spaces (a blank line stays empty), a blank line
    between one text and the next. Shared by `build` and `describe`."""
    lines = ["next steps:"]
    for number, text in enumerate(texts):
        if number:
            lines.append("")
        lines += [f"  {line}" if line else "" for line in text.splitlines()]
    return lines


def get_param_help(
    cli_help: str,
    pattern: str,
    note: str = "",
    deprecated: str | None = None,
) -> str:
    """The help of a param: its `cli_help`, ` (pattern: <pattern>)`, the
    `note` (where a default comes from, why it is required) and
    ` (deprecated: <reason>)`, the parts that are empty dropped, joined by
    one space."""
    return " ".join(
        part
        for part in (
            cli_help,
            f"(pattern: {pattern})" if pattern else "",
            note,
            f"(deprecated: {deprecated})" if deprecated else "",
        )
        if part
    )


def read_params(
    namespace: argparse.Namespace, options: Mapping[str, Param]
) -> dict[str, str]:
    """The adapter from a parsed line to the `given` of `Params`: the
    options of the class that were set, by name (`None` or absent is not
    set, `""` is set and kept); `Params` stays free of argparse."""
    given = {}
    for name in options:
        value = getattr(namespace, name, None)
        if value is not None:
            given[name] = value
    return given


def regexp_validator(pattern: str, value: str) -> str:
    """The `type` of an option that has a `pattern`, as
    `partial(regexp_validator, param.pattern)`: `value` if the whole of it
    matches (`re.fullmatch`, the way `params.check_value` does; an empty
    pattern accepts any), else `argparse.ArgumentTypeError` naming the
    pattern, which argparse prints as a usage error (exit 2)."""
    if pattern and not re.fullmatch(pattern, value):
        raise argparse.ArgumentTypeError(
            f"{value!r} does not match the pattern {pattern}"
        )
    return value
