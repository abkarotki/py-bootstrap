"""The CLI::

    bootstrap [--verbosity LEVEL] build [--dest DIR] [--force] [--dry-run]
              <bootstrap> [<params>]

`<bootstrap>` is an id (`py/library`) or a path (begins with `./`, `../`, `/`
or `~`; see `py_bootstrap.discovery.is_path`).

Two phases of parsing: the static part first (the command, the options of
`build`, the id), then the target is loaded and its params are added to a
parser that reads the rest of the line. Nothing but the target is imported.
It replaces `py_bootstrap.scripts.bootstrap`, which stays until the
slice is done.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from py_bootstrap.params import Param


def option_name(param: Param) -> str:
    """The CLI option of a param: `author_email` is `--author-email`."""
    raise NotImplementedError


def build_parser() -> argparse.ArgumentParser:
    """The root parser, `bootstrap`, with no plugin loaded.

    It has the global `--verbosity` and a sub-parser per command (now
    `build`; `list`, `describe`, `export` join it slice by slice). The
    sub-parser `build` has `--dest` (default the current directory),
    `--force`, `--dry-run`, the `<bootstrap>` reference, and takes the rest
    of the line as the params it cannot know yet. It is the first phase
    of `main` and what `sphinx-argparse` renders.
    """
    raise NotImplementedError


def build_target_parser(reference: str) -> argparse.ArgumentParser:
    """The root parser of `build_parser`, with the params of one bootstrap
    added to its sub-parser `build`: the second phase of `main`, and the
    parser that prints `bootstrap build <reference> --help`.

    A required param is a required option; an optional one shows its
    default or the way it is derived; the help has the description of the
    bootstrap and the number of its files (data of `plan.describe`).
    A bootstrap that cannot be loaded is a `BrokenBootstrapError`.
    """
    raise NotImplementedError


def main(argv: Sequence[str] | None = None) -> int:
    """Run; return the exit code.

    0 on success. A `BootstrapError` prints its message to stderr and gives
    1; a usage error gives 2. `--dry-run` prints the files that would be
    written, one path per line, and writes nothing.
    """
    raise NotImplementedError
