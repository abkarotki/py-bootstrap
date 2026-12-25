"""Params: the values a bootstrap is built from, as a class.

An attribute of a `Params` class is a param. A `Param` is an option (the
CLI `--name`, the keyword `name=` of `build`, the placeholder `@NAME@`);
a `@computed` method is a value derived from the options, not an option.
Classes are composed by inheritance (the mixins below); the loader mixes
the classes of the includes and of the domain into the one of a bootstrap.

The params of `build` are those the templates use, directly or through a
`@computed`; see `plan.describe` and `plan.diagnose`.
"""

from __future__ import annotations

import importlib.metadata
import re
import subprocess
from collections.abc import Callable, Mapping
from typing import Any, Union, cast, overload

from py_bootstrap.errors import (
    BootstrapError,
    InvalidParamError,
    MissingValueError,
    UnknownParamError,
)

RELEASE = re.compile(r"(\d+)\.(\d+)\.(\d+)")
"""The release part at the start of a version."""

Default = Union[str, Callable[["Params"], str], None]
"""A constant, a function of the params, or `None`: required."""


class Param:
    """An option: a descriptor.

    Read on a class it gives the `Param`, read on an instance it gives the
    value (given, else the default, else `MissingValueError`).
    """

    name: str
    """Set by `__set_name__`: `author_email` is `@AUTHOR_EMAIL@`,
    `--author-email`, `author_email=`."""

    default: Default
    """`None` makes it required. A function may read other params; one
    that raises `MissingValueError` makes it required too (`author` with
    no `git config`)."""

    pattern: str
    """A regular expression the whole value must match; empty: any. It is
    shown by `--help` and `describe`, checked by `check_value`."""

    cli_help: str
    """One line, shown by `--help` and `describe`."""

    deprecated: str | None
    """The reason it is kept for the includers (`use @NEW@`), or `None`.
    A deprecated value is read as any other; `diagnose` does not call it
    unused, and a build that names it warns."""

    def __init__(
        self,
        default: Default = None,
        *,
        pattern: str = "",
        cli_help: str = "",
        deprecated: str | None = None,
    ) -> None:
        self.name = ""
        self.default = default
        self.pattern = pattern
        self.cli_help = cli_help
        self.deprecated = deprecated

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = name
        _check_reason(name, self.deprecated)

    @property
    def default_from(self) -> str | None:
        """Where a derived default comes from, for `describe` and `--help`:
        `None` for a constant or no default; for a function the `source` it
        carries (`git_config` and `pin` do), else `"derived"`."""
        if not callable(self.default):
            return None
        return cast(str, getattr(self.default, "source", "derived"))

    @overload
    def __get__(self, instance: None, owner: type) -> Param: ...

    @overload
    def __get__(self, instance: Params, owner: type) -> str: ...

    def __get__(self, instance: Params | None, owner: type) -> Any:
        if instance is None:
            return self
        return instance._get_param_value(self)


def _check_reason(name: str, reason: object) -> None:
    """`reason` is `None` or a `str` with something in it; else a
    `BootstrapError` naming the attribute `name`."""
    if reason is None:
        return
    if not isinstance(reason, str) or not reason.strip():
        raise BootstrapError(
            f"{name}: deprecated must be a non-empty str (the reason), "
            f"not {reason!r}"
        )


class computed:  # noqa: N801 - a decorator, spelled like one
    """A derived value: a method of a `Params` class that returns a string
    (anything else is a `BootstrapError` naming it).

    Bare (`@computed`) or called with `deprecated=` (`@computed(deprecated=
    "use @NEW@")`); a call with nothing is a `TypeError`.

    Lazy and cached per instance; not an option, so it cannot be given.
    What it reads brings those params: a template that uses it makes the
    params it reads required (or optional, by their defaults).
    """

    name: str

    func: Callable[[Any], str]

    deprecated: str | None
    """As `Param.deprecated`."""

    @overload
    def __new__(
        cls, func: Callable[[Any], str], *, deprecated: str | None = None
    ) -> computed: ...

    @overload
    def __new__(  # type: ignore[misc]  # the call with deprecated= gives the decorator
        cls, func: None = None, *, deprecated: str
    ) -> Callable[[Callable[[Any], str]], computed]: ...

    def __new__(
        cls,
        func: Callable[[Any], str] | None = None,
        *,
        deprecated: str | None = None,
    ) -> Any:
        if func is None:
            if deprecated is None:
                raise TypeError(
                    "computed needs a function or deprecated=: use @computed"
                )
            return lambda function: cls(function, deprecated=deprecated)
        _check_reason(func.__name__, deprecated)
        self = super().__new__(cls)
        self.func = func
        self.name = func.__name__
        self.deprecated = deprecated
        return self

    def __getnewargs_ex__(self) -> tuple[tuple[Any, ...], dict[str, Any]]:
        """What `copy` and `pickle` give `__new__` back."""
        return (self.func,), {"deprecated": self.deprecated}

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = name

    @overload
    def __get__(self, instance: None, owner: type) -> computed: ...

    @overload
    def __get__(self, instance: Params, owner: type) -> str: ...

    def __get__(self, instance: Params | None, owner: type) -> Any:
        if instance is None:
            return self
        return instance._get_param_value(self)


class Undefined(str):
    """What a silent `Params` gives for a value it cannot derive.

    A string, so a `@computed` that concatenates or formats goes on and
    its other reads are seen. The value itself is of no use.
    """


UNDEFINED = Undefined("<undefined>")


class Params:
    """The base of every `Params` class.

    Two modes. **Strict** (the default): a value that cannot be derived
    raises `MissingValueError`. **Silent**: it is `UNDEFINED`, its root
    param is noted in `missing`, and a `@computed` that fails on
    `UNDEFINED` is `UNDEFINED` too; `accessed` collects every name read.
    `describe` and `diagnose` read the used names in silent mode, so a
    `@computed` that reads two options shows both. A silent instance
    checks no pattern and writes nothing.

    It knows nothing of argparse or of files: the CLI reads `options()`
    and passes the values to the constructor, the templates read
    `params["name"]`. Every value, given or default, is checked by its
    `pattern` when it is first read; a cycle of defaults is a plain
    `BootstrapError` (not `MissingValueError`).
    """

    accessed: set[str]
    """The names read so far, derived values included."""

    missing: list[str]
    """Silent mode: the params that must be given, in the order met."""

    reasons: dict[str, str]
    """Silent mode: why a param of `missing` has no value, when its default
    said so (`git config user.name is not set`); a required param with no
    default has no entry."""

    def __init__(
        self, given: Mapping[str, str] | None = None, *, silent: bool = False
    ) -> None:
        """`given`: values by name. A name that is no option of the class
        is `UnknownParamError`."""
        given = dict(given or {})
        stray = sorted(set(given) - set(type(self).options()))
        if stray:
            raise UnknownParamError(
                "not options of this bootstrap: " + ", ".join(stray), stray
            )
        self._given = given
        self._silent = silent
        self._cache: dict[str, str] = {}
        self._busy: set[str] = set()
        self.accessed = set()
        self.missing = []
        self.reasons = {}

    @classmethod
    def declared(cls) -> dict[str, Param | computed]:
        """All the params and derived values of the class, by name,
        inherited ones included."""
        result: dict[str, Param | computed] = {}
        for klass in reversed(cls.__mro__):
            for name, attr in vars(klass).items():
                if isinstance(attr, (Param, computed)):
                    result[name] = attr
        return result

    @classmethod
    def options(cls) -> dict[str, Param]:
        """The `Param`s of `declared`: what can be given."""
        return {
            name: attr
            for name, attr in cls.declared().items()
            if isinstance(attr, Param)
        }

    def __getitem__(self, name: str) -> str:
        """The value of a param or a derived value by name (lower case),
        for the renderer. `MissingValueError` if there is none, `KeyError`
        if the class has no such name."""
        if name not in type(self).declared():
            raise KeyError(name)
        return cast(str, getattr(self, name))

    def _get_param_value(self, attr: Param | computed) -> str:
        try:
            return self._derive(attr)
        except MissingValueError as miss:
            if not self._silent:
                raise
            root = miss.name or attr.name
            if root not in self.missing:
                self.missing.append(root)
            cause = miss.__cause__
            if isinstance(cause, MissingValueError) and cause.args:
                self.reasons.setdefault(root, str(cause.args[0]))
            return UNDEFINED

    def _derive(self, attr: Param | computed) -> str:
        name = attr.name
        self.accessed.add(name)
        if name in self._cache:
            return self._cache[name]
        if name in self._busy:
            raise BootstrapError(f"a cycle of defaults at {name!r}")
        self._busy.add(name)
        try:
            value = self._compute(attr)
        finally:
            self._busy.discard(name)
        self._cache[name] = value
        return value

    def _compute(self, attr: Param | computed) -> str:
        if isinstance(attr, computed):
            try:
                value = attr.func(self)
            except BootstrapError:
                raise
            except Exception:
                if not self._silent:
                    raise
                return UNDEFINED  # it did not survive UNDEFINED
            if not isinstance(value, str):
                raise BootstrapError(
                    f"{attr.name}: a @computed must return a str, "
                    f"not {type(value).__name__}"
                )
            return value
        if attr.name in self._given:
            value = self._given[attr.name]
        elif attr.default is None:
            raise MissingValueError(
                f"{attr.name}: required and not given", attr.name
            )
        elif callable(attr.default):
            try:
                value = attr.default(self)
            except MissingValueError as miss:
                if miss.name:
                    raise
                raise MissingValueError(
                    f"{attr.name}: no value could be derived: {miss}",
                    attr.name,
                ) from miss
            if not isinstance(value, str):
                raise BootstrapError(
                    f"{attr.name}: a default must return a str, "
                    f"not {type(value).__name__}"
                )
        else:
            value = attr.default
        return value if self._silent else check_value(attr, value)


def check_value(param: Param, value: str) -> str:
    """Return `value` if the whole of it matches the `pattern` of `param`
    (an empty pattern accepts any), else raise `InvalidParamError`.

    `Params` calls it when a value is read (the API and the defaults); the
    CLI checks the same pattern earlier with `cli.regexp_validator`, so
    both read `pattern` as a whole-value match.
    """
    if param.pattern and not re.fullmatch(param.pattern, value):
        raise InvalidParamError(
            f"{param.name}={value!r} is not valid: it must match "
            f"{param.pattern!r}",
            param.name,
            value,
        )
    return value


class _Derivation:
    """A default function that says where its value comes from: `source`,
    a short phrase for `describe` and `--help`."""

    def __init__(self, source: str, get: Callable[[Params], str]) -> None:
        self.source = source
        self._get = get

    def __call__(self, params: Params) -> str:
        return self._get(params)


def git_config(key: str) -> Callable[[Params], str]:
    """A default read from `git config KEY` of the current directory; none
    set, or no `git`: `MissingValueError` (`UNDEFINED` in a silent `Params`).
    Its `source` is `git config KEY`.
    """

    def get(params: Params) -> str:
        try:
            result = subprocess.run(["git", "config", key], capture_output=True)
        except OSError:
            raise MissingValueError(f"git config {key}: no git") from None
        try:
            value = result.stdout.decode("utf-8").strip()
        except UnicodeDecodeError:
            raise MissingValueError(
                f"git config {key} is not valid UTF-8"
            ) from None
        if result.returncode or not value:
            raise MissingValueError(f"git config {key} is not set")
        return value

    return _Derivation(f"git config {key}", get)


def pin(
    dist: str,
    version: Callable[[str], str] = importlib.metadata.version,
) -> Callable[[Params], str]:
    """A default: the range of the installed distribution `dist`.

    `1.2.3` gives `>=1.2.3,<1.3`, `0.11.0` gives `>=0.11.0,<0.12`; a
    pre-release or a local part is cut off; a version that is no release
    raises `MissingValueError`, so does a distribution that is not
    installed; the message says which. `version` is the lookup, for tests.
    Its `source` is `the installed version of DIST`.
    """

    def get(_: Params) -> str:
        try:
            text = version(dist)
        except importlib.metadata.PackageNotFoundError:
            raise MissingValueError(
                f"{dist} is not installed, so it cannot be pinned"
            ) from None
        found = RELEASE.match(text)
        if found is None:
            raise MissingValueError(
                f"the version of {dist} is {text!r}, which is no release"
                " (X.Y.Z)"
            )
        major, minor, patch = (int(part) for part in found.groups())
        return f">={major}.{minor}.{patch},<{major}.{minor + 1}"

    return _Derivation(f"the installed version of {dist}", get)


def _words(name: str) -> list[str]:
    return re.split(r"[-_]", name)


class NameParams(Params):
    """`name` (kebab or snake case) and what is derived from it:
    `python_name`, `hyphen_name`, `upper_name`, `class_name`, `title`."""

    name = Param(
        pattern=r"[a-z][a-z0-9]*([-_][a-z0-9]+)*",
        cli_help="kebab or snake case",
    )

    @computed
    def python_name(self) -> str:
        return "_".join(_words(self.name))

    @computed
    def hyphen_name(self) -> str:
        return "-".join(_words(self.name))

    @computed
    def upper_name(self) -> str:
        return self.python_name.upper()

    @computed
    def class_name(self) -> str:
        return "".join(word.title() for word in _words(self.name))

    @computed
    def title(self) -> str:
        return " ".join(word.title() for word in _words(self.name))
