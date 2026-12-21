"""Errors of the tool.

Every error the user can cause is a `BootstrapError`: the CLI prints its
message and exits with a non-zero code, the API raises it. Anything else is
a bug of the tool.

The errors have no constructors of their own: they are built from the
standard `*args` and so stay picklable. `args[0]` is the message, the
next ones are the data of the error, in the order each class documents;
the properties read them back by name.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath


class BootstrapError(Exception):
    """The base of the errors a user can cause: `BootstrapError(message)`.

    `str(error)` is `args[0]` whatever the other args are (they are data, not
    text); there is no constructor, so every error stays picklable.
    """

    def __str__(self) -> str:
        return str(self.args[0]) if self.args else ""


class UnknownBootstrapError(BootstrapError):
    """The id names no bootstrap (`domain/name`), or is not of that form.

    `args`: message, id.
    """

    @property
    def id(self) -> str:
        return self.args[1]


class BrokenBootstrapError(BootstrapError):
    """A bootstrap or its domain cannot be loaded; `reason` says why.

    Raised for the target of a command: a broken plugin does not break the
    commands of the others; `list` reports it as data instead of raising.

    `args`: message, id, reason.
    """

    @property
    def id(self) -> str:
        return self.args[1]

    @property
    def reason(self) -> str:
        return self.args[2]


class IncludeError(BootstrapError):
    """A cycle of `INCLUDES`, an unknown include, an include inside the
    directory of its includer, or two includes that bring one path while
    the includer has no file of its own there.

    `args`: message, path (a `PurePosixPath` of the clashing file, or
    `None`).
    """

    @property
    def path(self) -> PurePosixPath | None:
        return self.args[1] if len(self.args) > 1 else None


class UnknownPlaceholderError(BootstrapError):
    """A template uses `@NAME@` that is not a param.

    `name` is as written in the template (upper case); `where` is the path of
    the file in the bootstrap as it is there, with `.tmpl`; `line` is 1-based;
    both are in the message: `a.txt.tmpl:2: unknown placeholder @X@`.

    `args`: message, name, where, line.
    """

    @property
    def name(self) -> str:
        return self.args[1]

    @property
    def where(self) -> str:
        return self.args[2]

    @property
    def line(self) -> int:
        return self.args[3]


class MissingParamsError(BootstrapError):
    """Required params were not given; `names` lists all of them.

    `args`: message, names (a `list[str]`).
    """

    @property
    def names(self) -> list[str]:
        return self.args[1]


class MissingValueError(BootstrapError):
    """A default cannot be derived (no `git config`, no release).

    A default raises it bare, `MissingValueError()`. The `Param` whose
    default it is raises it again with its name, unless the error already
    has one: a default that reads a missing `name` leaves `name` required,
    not itself. Inside `Params` it means "ask the user": the param is
    required; outside, it is the error of a value that is neither given
    nor derivable. A cycle of defaults is not this error but a plain
    `BootstrapError`.

    `args`: message, name; both optional, `name` is `None` when absent.
    """

    @property
    def name(self) -> str | None:
        return self.args[1] if len(self.args) > 1 else None


class UnknownParamError(BootstrapError):
    """A given name is no option of the bootstrap: a typo, a derived
    value, or a param that no template uses.

    `args`: message, names (a `list[str]`).
    """

    @property
    def names(self) -> list[str]:
        return self.args[1]


class InvalidParamError(BootstrapError):
    """A given value does not match the `pattern` of its param.

    `args`: message, name, value.
    """

    @property
    def name(self) -> str:
        return self.args[1]

    @property
    def value(self) -> str:
        return self.args[2]


class DestinationError(BootstrapError):
    """A rendered path leaves the destination (`--where ../up`).

    `args`: message, path.
    """

    @property
    def path(self) -> str:
        return self.args[1]


class ConflictError(BootstrapError):
    """Files exist and the conflict mode is `ERROR`; `paths` lists all.

    `args`: message, paths (a `list[Path]`).
    """

    @property
    def paths(self) -> list[Path]:
        return self.args[1]
