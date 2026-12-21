"""The command `list`: the installed bootstraps."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from typing import Literal

from py_bootstrap.bootstrap import Bootstrap
from py_bootstrap.cli.common import Command
from py_bootstrap.discovery import Listed, list_bootstraps


def prepare_cli_parser(
    list_parser: argparse.ArgumentParser, bootstrap: Bootstrap | None
) -> None:
    """The options of `list`: `--output`; it has no params of a bootstrap."""
    list_parser.add_argument(
        "--output",
        choices=("text", "json"),
        default="text",
        help="the format of the list (default: text)",
    )


def format_listing(
    listed: Sequence[Listed], output: Literal["text", "json"]
) -> str:
    """The text of `bootstrap list` for entries already sorted, with no
    trailing newline; empty for no entries in the text form, `[]` in JSON.

    Text: one line per entry, `id`, two spaces, the description stripped
    and cut to its first line (an empty one gives the bare id, no padding);
    the ids padded to the longest; a broken one has `BROKEN: <first line
    of the reason>` in place of the description. JSON: `json.dumps`
    with `indent=2` and `ensure_ascii=False` of a list of
    `{"id", "description", "reason"}`.
    """
    if output == "json":
        return json.dumps(
            [
                {
                    "id": item.id,
                    "description": item.description,
                    "reason": item.reason,
                }
                for item in listed
            ],
            indent=2,
            ensure_ascii=False,
        )
    width = max((len(item.id) for item in listed), default=0)
    lines = []
    for item in listed:
        if item.reason is None:
            text = _cut_to_first_line(item.description)
        else:
            text = f"BROKEN: {_cut_to_first_line(item.reason)}"
        lines.append(f"{item.id:<{width}}  {text}" if text else item.id)
    return "\n".join(lines)


def _cut_to_first_line(text: str) -> str:
    lines = text.strip().splitlines()
    return lines[0].strip() if lines else ""


def run(namespace: argparse.Namespace, bootstrap: Bootstrap | None) -> int:
    """Print `format_listing(list_bootstraps(), namespace.output)` and a
    newline, nothing for an empty text listing; always 0."""
    text = format_listing(list_bootstraps(), namespace.output)
    if text:
        print(text)
    return 0


COMMAND = Command(
    cli_help="list the installed bootstraps",
    prepare_cli_parser=prepare_cli_parser,
    run=run,
)
