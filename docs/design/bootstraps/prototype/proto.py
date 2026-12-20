"""Prototype of the core of the redesign, version 2. Not the code of the
package.

The params of a bootstrap are a class (`Params`): an attribute is a param,
a `Param` is an option, a `@computed` method is derived and is not an
option. Params are composed by inheritance (mixins by theme), the
bootstrap's own class and the classes of its includes and domain are
combined by the loader. `diagnose` compares what is declared with what the
templates use.

The first version (a dict of params by name) is kept in `v1-dict-params/`.
"""

from __future__ import annotations

import importlib.metadata
import re
import subprocess
import typing as t
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

PLACEHOLDER = re.compile(r"@@|@([A-Z][A-Z0-9_]*)@")
NAME_CRE = re.compile(r"^[a-z][a-z0-9]*([-_][a-z0-9]+)*$")


class BootstrapError(Exception): ...


class UnknownPlaceholder(BootstrapError): ...


class UnknownParam(BootstrapError): ...


class MissingParams(BootstrapError):
    def __init__(self, names: list[str]):
        super().__init__(f"required and not given: {', '.join(names)}")
        self.names = names


class Conflict(BootstrapError): ...


class Missing(Exception):
    """A value cannot be derived, the user must give it.

    `root` is the name of the param to give; a default that does not know
    its own name raises it bare, the `Param` fills it in.
    """

    def __init__(self, root: str | None = None):
        super().__init__(root)
        self.root = root


class Undefined(str):
    """What a silent `Params` returns for a value it cannot derive: a string,
    so a `@computed` that concatenates or formats goes on and its other
    reads are seen. The value itself is of no use."""

    def __repr__(self) -> str:
        return "UNDEFINED"


UNDEFINED = Undefined("<undefined>")


# -- placeholders -----------------------------------------------------------


def scan(text: str) -> set[str]:
    """Names of the placeholders in a text, `@@` is not one."""
    return {m.group(1) for m in PLACEHOLDER.finditer(text) if m.group(1)}


def render(text: str, values: Params, where: str = "") -> str:
    def sub(m: re.Match[str]) -> str:
        if m.group(1) is None:
            return "@"
        try:
            return values[m.group(1).lower()]
        except KeyError:
            line = text.count("\n", 0, m.start()) + 1
            raise UnknownPlaceholder(
                f"{where}:{line}: unknown placeholder {m.group(0)}"
            ) from None

    return PLACEHOLDER.sub(sub, text)


# -- params -----------------------------------------------------------------

Default = t.Union[str, t.Callable[["Params"], str], None]


class Param:
    """An option: given by the user, else a default, else required."""

    name = ""

    def __init__(
        self, default: Default = None, pattern: str = "", cli_help: str = ""
    ):
        self.default = default
        self.pattern = pattern
        self.cli_help = cli_help

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = name

    @t.overload
    def __get__(self, instance: None, owner: type) -> Param: ...
    @t.overload
    def __get__(self, instance: Params, owner: type) -> str: ...
    def __get__(self, instance: Params | None, owner: type) -> t.Any:
        return self if instance is None else instance._get_param_value(self)

    @property
    def flag(self) -> str:
        return "--" + self.name.replace("_", "-")


class computed:
    """A derived value: a method of the class, not an option, lazy."""

    def __init__(self, func: t.Callable[[t.Any], str]):
        self.func = func
        self.name = func.__name__
        self.cli_help = func.__doc__ or ""

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = name

    @t.overload
    def __get__(self, instance: None, owner: type) -> computed: ...
    @t.overload
    def __get__(self, instance: Params, owner: type) -> str: ...
    def __get__(self, instance: Params | None, owner: type) -> t.Any:
        return self if instance is None else instance._get_param_value(self)


Attr = t.Union[Param, computed]


class Params:
    """The values of a build. Subclasses declare the params."""

    def __init__(
        self, given: Mapping[str, str] | None = None, *, silent: bool = False
    ):
        """Strict (default): a value that cannot be derived raises `Missing`.
        Silent: it is `UNDEFINED` and its root is noted in `missing`; a
        `@computed` that fails on it is `UNDEFINED` too. The silent mode is
        how `describe` and `diagnose` find all the params a template reads.
        """
        self._given = dict(given or {})
        self._cache: dict[str, str] = {}
        self._busy: set[str] = set()
        self._silent = silent
        self.accessed: set[str] = set()
        self.missing: list[str] = []

    @classmethod
    def declared(cls) -> dict[str, Attr]:
        res: dict[str, Attr] = {}
        for klass in reversed(cls.__mro__):
            for name, attr in vars(klass).items():
                if isinstance(attr, (Param, computed)):
                    res[name] = attr
        return res

    @classmethod
    def options(cls) -> dict[str, Param]:
        return {
            n: a for n, a in cls.declared().items() if isinstance(a, Param)
        }

    def _get_param_value(self, attr: Attr) -> str:
        try:
            return self._derive(attr)
        except Missing as miss:
            if not self._silent:
                raise
            root = miss.root or attr.name
            if root not in self.missing:
                self.missing.append(root)
            return UNDEFINED

    def _derive(self, attr: Attr) -> str:
        name = attr.name
        self.accessed.add(name)
        if name in self._cache:
            return self._cache[name]
        if name in self._busy:
            raise BootstrapError(f"a cycle of defaults at {name!r}")
        self._busy.add(name)
        try:
            if isinstance(attr, computed):
                try:
                    value = attr.func(self)
                except (Missing, BootstrapError):
                    raise
                except Exception:
                    if not self._silent:
                        raise
                    value = UNDEFINED  # it did not survive UNDEFINED
            elif name in self._given:
                value = self._given[name]
                if attr.pattern and not re.match(attr.pattern, value):
                    raise BootstrapError(
                        f"{attr.flag}={value!r} is not valid: {attr.cli_help}"
                    )
            elif attr.default is None:
                raise Missing(name)
            elif callable(attr.default):
                try:
                    value = attr.default(self)
                except Missing as miss:
                    raise Missing(miss.root or name) from None
            else:
                value = attr.default
        finally:
            self._busy.discard(name)
        self._cache[name] = value
        return value

    def __getitem__(self, name: str) -> str:
        if name not in type(self).declared():
            raise KeyError(name)
        return t.cast(str, getattr(self, name))


def words(name: str) -> list[str]:
    return re.split(r"[-_]", name)


def git_config(key: str) -> t.Callable[[Params], str]:
    def get(_: Params) -> str:
        res = subprocess.run(
            ["git", "config", key], capture_output=True, text=True
        )
        if res.returncode or not res.stdout.strip():
            raise Missing()
        return res.stdout.strip()

    return get


RELEASE = re.compile(r"^(\d+)\.(\d+)\.(\d+)")


def pin(
    dist: str,
    version: t.Callable[[str], str] = importlib.metadata.version,
) -> t.Callable[[Params], str]:
    """The default of a param: the range of the installed distribution.

    `1.2.3` gives `>=1.2.3,<1.3`, `0.11.0` gives `>=0.11.0,<0.12`: the
    next minor is the border. A pre-release or a local part is cut off.
    """

    def get(_: Params) -> str:
        m = RELEASE.match(version(dist))
        if m is None:
            raise Missing()
        major, minor, patch = (int(g) for g in m.groups())
        return f">={major}.{minor}.{patch},<{major}.{minor + 1}"

    return get


# -- the built-in mixins, by theme -------------------------------------------


class NameParams(Params):
    name = Param(pattern=NAME_CRE.pattern, cli_help="kebab or snake case")

    @computed
    def python_name(self) -> str:
        return "_".join(words(self.name))

    @computed
    def hyphen_name(self) -> str:
        return "-".join(words(self.name))

    @computed
    def upper_name(self) -> str:
        return self.python_name.upper()

    @computed
    def class_name(self) -> str:
        return "".join(w.title() for w in words(self.name))

    @computed
    def title(self) -> str:
        return " ".join(w.title() for w in words(self.name))


class DescriptionParams(Params):
    description = Param(default="", cli_help="one line")


class AuthorParams(Params):
    author = Param(default=git_config("user.name"))
    author_email = Param(default=git_config("user.email"))


class DateParams(Params):
    year = Param(default="2026")


class PythonVersionParams(Params):
    python = Param(default="3.13")

    @computed
    def python_version_major(self) -> str:
        return self.python.split(".")[0]

    @computed
    def python_version_minor(self) -> str:
        return self.python.split(".")[1]


class RepoParams(Params):
    repo = Param(default="")


# -- bootstraps -------------------------------------------------------------


@dataclass
class Bootstrap:
    root: Path
    params: type[Params] = Params  # the class of the descriptor
    includes: list["Bootstrap"] = field(default_factory=list)
    domain_params: type[Params] | None = None  # of its domain

    def files(self) -> dict[Path, tuple[Path, "Bootstrap"]]:
        """Template relative path -> (source, owner); own files win.

        Two includes on one path are an error, unless the includer has
        the file itself: that is how it settles the clash.
        """
        own: dict[Path, tuple[Path, Bootstrap]] = {}
        for src in sorted(self.root.rglob("*")):
            rel = src.relative_to(self.root)
            if not src.is_file() or "__pycache__" in rel.parts:
                continue
            if rel == Path("__init__.py"):  # the descriptor
                continue
            own[rel] = (src, self)

        res: dict[Path, tuple[Path, Bootstrap]] = {}
        from_include: dict[Path, Bootstrap] = {}
        for inc in self.includes:
            for rel, item in inc.files().items():
                if rel in own:
                    continue
                if rel in res and from_include[rel] is not inc:
                    raise Conflict(f"{rel} comes from two includes")
                res[rel] = item
                from_include[rel] = inc
        res.update(own)
        return res


def compose_params(b: Bootstrap) -> type[Params]:
    """The own class first, then the includes, then the domain's.

    A class that another one in the list inherits is dropped: the MRO of
    the combined class stays consistent.
    """
    bases: list[type[Params]] = [b.params]
    bases += [compose_params(inc) for inc in b.includes]
    if b.domain_params is not None:
        bases.append(b.domain_params)
    unique: list[type[Params]] = []
    for base in bases:
        if base not in unique:
            unique.append(base)
    kept = [
        base
        for base in unique
        if not any(o is not base and issubclass(o, base) for o in unique)
    ]
    if len(kept) == 1:
        return kept[0]
    return type("Params", tuple(kept), {})


def dest_rel(rel: Path, values: Params, where: str) -> Path:
    parts = []
    for i, part in enumerate(rel.parts):
        if part.startswith("dot-"):
            part = "." + part[len("dot-") :]
        if i == len(rel.parts) - 1 and part.endswith(".tmpl"):
            part = part.removesuffix(".tmpl")
        parts.append(render(part, values, where))
    return Path(*parts)


def is_template(rel: Path) -> bool:
    return rel.name.endswith(".tmpl")


def used_names(b: Bootstrap) -> set[str]:
    used: set[str] = set()
    for rel, (src, _) in b.files().items():
        used |= scan(rel.as_posix())
        if is_template(rel):
            used |= scan(src.read_text())
    return {n.lower() for n in used}


# -- describe, diagnose, plan ------------------------------------------------


@dataclass
class Classified:
    required: list[Param]
    optional: list[Param]
    unknown: list[str]
    accessed: set[str]


def classify(cls: type[Params], used: set[str]) -> Classified:
    """What the used names ask for: evaluated lazily, with no values.

    A name that raises `Missing` makes its root required; the options the
    evaluation touches (also through a `@computed`) and that have a value
    are optional.
    """
    declared = cls.declared()
    unknown = sorted(n for n in used if n not in declared)
    probe = cls(silent=True)
    for name in sorted(used - set(unknown)):
        probe[name]
    roots = probe.missing
    options = cls.options()
    required = [options[n] for n in dict.fromkeys(roots) if n in options]
    optional = [
        options[n]
        for n in sorted(probe.accessed)
        if n in options and n not in roots
    ]
    return Classified(required, optional, unknown, probe.accessed)


@dataclass
class Described:
    required: list[Param]  # to be given
    optional: list[Param]  # may be given, a default exists


def describe(b: Bootstrap) -> Described:
    c = classify(compose_params(b), used_names(b))
    if c.unknown:
        raise UnknownPlaceholder(
            "not declared: " + ", ".join(f"@{n.upper()}@" for n in c.unknown)
        )
    return Described(c.required, c.optional)


@dataclass
class Diagnosis:
    unknown: list[str]  # used, not declared: a typo
    unused_own: list[str]  # declared by the bootstrap itself, not used


def diagnose(b: Bootstrap) -> Diagnosis:
    """Declared against used. What the bootstrap declares itself must be
    used (directly or by a `@computed` that is); what it inherits may not."""
    used = used_names(b)
    c = classify(compose_params(b), used)
    own = {
        n for n, a in vars(b.params).items() if isinstance(a, (Param, computed))
    }
    return Diagnosis(c.unknown, sorted(own - used - c.accessed))


@dataclass
class PlannedFile:
    dest: Path
    content: bytes


@dataclass
class Plan:
    files: list[PlannedFile]

    def apply(self, on_conflict: str = "error") -> None:
        clash = [f.dest for f in self.files if f.dest.exists()]
        if clash and on_conflict == "error":
            raise Conflict("exists: " + ", ".join(map(str, clash)))
        for f in self.files:
            if f.dest.exists() and on_conflict == "skip":
                continue
            f.dest.parent.mkdir(parents=True, exist_ok=True)
            f.dest.write_bytes(f.content)


def plan(b: Bootstrap, dest: Path, given: Mapping[str, str]) -> Plan:
    """Everything is read, rendered and checked here; nothing is written."""
    cls = compose_params(b)
    desc = describe(b)
    asked = {p.name for p in desc.required + desc.optional}
    stray = sorted(set(given) - asked)
    if stray:
        raise UnknownParam(
            "not options of this bootstrap: " + ", ".join(stray)
        )
    absent = [p.name for p in desc.required if p.name not in given]
    if absent:
        raise MissingParams(absent)
    values = cls(given)
    dest = dest.resolve()
    files = []
    for rel, (src, _) in b.files().items():
        where = rel.as_posix()
        out = (dest / dest_rel(rel, values, where)).resolve()
        if not out.is_relative_to(dest):
            raise BootstrapError(f"{where}: renders outside the destination")
        if is_template(rel):
            content = render(src.read_text(), values, where)
            files.append(PlannedFile(out, content.encode()))
        else:
            files.append(PlannedFile(out, src.read_bytes()))
    return Plan(files)
