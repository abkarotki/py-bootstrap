"""The command `describe`: what a bootstrap asks for."""

from __future__ import annotations

import argparse
import json
from typing import Any, Literal

from py_bootstrap.bootstrap import Bootstrap
from py_bootstrap.cli.common import (
    Command,
    get_option_name,
    get_param_help,
    next_steps_lines,
)
from py_bootstrap.describe import describe_bootstrap


def prepare_cli_parser(
    describe_parser: argparse.ArgumentParser, bootstrap: Bootstrap | None
) -> None:
    """The options of `describe`: `--output` (`text`, the default, or
    `json`; anything else is a usage error) and the `<bootstrap>` reference.
    No params follow it: the same in both phases of parsing."""
    describe_parser.add_argument(
        "--output",
        choices=("text", "json"),
        default="text",
        help="the format of the description (default: text)",
    )
    describe_parser.add_argument(
        "reference", metavar="<bootstrap>", help="an id or a path"
    )


def format_description(
    data: dict[str, Any], output: Literal["text", "json"]
) -> str:
    """The text of `bootstrap describe` for the dict of `describe`, with no
    trailing newline.

    JSON: `json.dumps(data, indent=2, ensure_ascii=False)`.

    Text: the id; the description on the lines after it, stripped at its
    end (an empty one gives no line at all); then the sections `required:`,
    `optional:` and `files:` that are not empty, each after a blank line.
    A param is a line `  --kebab-name  <text>`, the names padded to the
    longest of the section, two spaces before the text; the text is the
    `cli_help`, ` (pattern: <pattern>)` if it has a pattern and then one
    note: in `required:` with a `reason`, ` (required: <reason>)`; in
    `optional:` with a plain default, ` (default: <repr of the value>)`
    (`''`, `'x'`, `"it's"`), with a derived one that has a `default_from`,
    ` (default: <default_from>)`, as it is, with no quotes. The parts that
    are not empty are joined by one space, and a param with no text at all
    is the bare name with no trailing spaces. A file is a line with its
    path, indented by two spaces as a param is. Then `next steps:` (when
    there are any), the texts under it as `next_steps_lines` sets them.
    """
    if output == "json":
        return json.dumps(data, indent=2, ensure_ascii=False)
    lines = [data["id"]]
    description = data["description"].rstrip()
    if description:
        lines.append(description)
    for section in ("required", "optional"):
        entries = data[section]
        if entries:
            lines += ["", f"{section}:"]
            lines += _param_lines(entries)
    if data["files"]:
        lines += ["", "files:", *(f"  {path}" for path in data["files"])]
    if data["next_steps"]:
        lines += ["", *next_steps_lines(data["next_steps"])]
    return "\n".join(lines)


def _param_lines(entries: list[dict[str, Any]]) -> list[str]:
    names = [get_option_name(entry["name"]) for entry in entries]
    width = max(len(name) for name in names)
    lines = []
    for name, entry in zip(names, entries):
        parts = [get_param_help(entry["cli_help"], entry["pattern"])]
        if entry.get("reason"):
            parts.append(f"(required: {entry['reason']})")
        elif entry.get("default") is not None:
            parts.append(f"(default: {entry['default']!r})")
        elif entry.get("default_from"):
            parts.append(f"(default: {entry['default_from']})")
        text = " ".join(part for part in parts if part)
        lines.append(f"  {name:<{width}}  {text}" if text else f"  {name}")
    return lines


def run(namespace: argparse.Namespace, bootstrap: Bootstrap | None) -> int:
    """Print `format_description(describe_bootstrap(bootstrap),
    namespace.output)` and a newline; 0. Nothing is written to disk."""
    assert bootstrap is not None, "describe gets its target"
    print(format_description(describe_bootstrap(bootstrap), namespace.output))
    return 0


COMMAND = Command(
    cli_help="show the params and the files of a bootstrap",
    prepare_cli_parser=prepare_cli_parser,
    run=run,
    needs_reference=True,
)
