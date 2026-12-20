"""Prototype of the core of the redesign. Not the code of the package.

It answers four questions of the design:

- does `@NAME@` render, escape and fail as the design says;
- are the options of `build` derived from what the templates use;
- does the plan know every file, and every error, before one is written;
- does composition by `INCLUDES` merge the files as the rules say.

The shapes (`Param`, `describe`, `plan`) are the API sketch of the design,
made to run.
"""

from __future__ import annotations

import importlib.metadata
import re
import subprocess
import typing as t
from dataclasses import dataclass, field
from pathlib import Path

PLACEHOLDER = re.compile(r"@@|@([A-Z][A-Z0-9_]*)@")
NAME_CRE = re.compile(r"^[a-z][a-z0-9]*([-_][a-z0-9]+)*$")


class BootstrapError(Exception): ...


class UnknownPlaceholder(BootstrapError): ...


class MissingParams(BootstrapError):
    def __init__(self, names: list[str]):
        super().__init__(f"required and not given: {', '.join(names)}")
        self.names = names


class Conflict(BootstrapError): ...


class Missing(Exception):
    """A default cannot be derived: the value must be given."""


# -- placeholders -----------------------------------------------------------


def scan(text: str) -> set[str]:
    """Names of the placeholders in a text, `@@` is not one."""
    return {m.group(1) for m in PLACEHOLDER.finditer(text) if m.group(1)}


def render(text: str, values: t.Mapping[str, str], where: str = "") -> str:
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

Default = t.Union[str, t.Callable[["Values"], str], None]


@dataclass(frozen=True)
class Param:
    name: str  # snake_case: `@AUTHOR_EMAIL@`, `--author-email`
    default: Default = None  # None: required
    pattern: str = ""
    help: str = ""

    @property
    def flag(self) -> str:
        return "--" + self.name.replace("_", "-")


class Values:
    """Lazy values: a default may read the others, a cycle is an error."""

    def __init__(self, params: t.Mapping[str, Param], given: dict[str, str]):
        self._params = params
        self._given = given
        self._cache: dict[str, str] = {}
        self._busy: set[str] = set()

    def __getitem__(self, name: str) -> str:
        if name in self._cache:
            return self._cache[name]
        param = self._params.get(name)
        if param is None:
            raise KeyError(name)
        if name in self._busy:
            raise BootstrapError(f"a cycle of defaults at {name!r}")
        self._busy.add(name)
        try:
            if name in self._given:
                value = self._given[name]
                if param.pattern and not re.match(param.pattern, value):
                    raise BootstrapError(
                        f"{param.flag}={value!r} is not valid: {param.help}"
                    )
            elif param.default is None:
                raise Missing(name)
            elif callable(param.default):
                value = param.default(self)
            else:
                value = param.default
        finally:
            self._busy.discard(name)
        self._cache[name] = value
        return value

    def __contains__(self, name: str) -> bool:
        return name in self._params


def words(name: str) -> list[str]:
    return re.split(r"[-_]", name)


def git_config(key: str) -> t.Callable[[Values], str]:
    def get(_: Values) -> str:
        res = subprocess.run(
            ["git", "config", key], capture_output=True, text=True
        )
        if res.returncode or not res.stdout.strip():
            raise Missing(key)
        return res.stdout.strip()

    return get


RELEASE = re.compile(r"^(\d+)\.(\d+)\.(\d+)")


def pin(
    dist: str,
    version: t.Callable[[str], str] = importlib.metadata.version,
) -> t.Callable[[Values], str]:
    """The default of a param: the range of the installed distribution.

    `1.2.3` gives `>=1.2.3,<1.3`, `0.11.0` gives `>=0.11.0,<0.12`: the
    next minor is the border, as the ingots promise. A pre-release or a
    local part of the version is cut off.
    """

    def get(_: Values) -> str:
        m = RELEASE.match(version(dist))
        if m is None:
            raise Missing(dist)
        major, minor, patch = (int(g) for g in m.groups())
        return f">={major}.{minor}.{patch},<{major}.{minor + 1}"

    return get


BUILTIN = {
    p.name: p
    for p in [
        Param("name", pattern=NAME_CRE.pattern, help="kebab or snake case"),
        Param("python_name", lambda v: "_".join(words(v["name"]))),
        Param("hyphen_name", lambda v: "-".join(words(v["name"]))),
        Param("upper_name", lambda v: "_".join(words(v["name"])).upper()),
        Param("class_name", lambda v: "".join(w.title() for w in words(v["name"]))),
        Param("title", lambda v: " ".join(w.title() for w in words(v["name"]))),
        Param("description", ""),
        Param("author", git_config("user.name")),
        Param("author_email", git_config("user.email")),
        Param("year", "2026"),
        Param("python", "3.13"),
        Param("python_major", lambda v: v["python"].split(".")[0]),
        Param("python_minor", lambda v: v["python"].split(".")[1]),
    ]
}


# -- bootstraps -------------------------------------------------------------


@dataclass
class Bootstrap:
    root: Path
    params: list[Param] = field(default_factory=list)  # declared by it
    includes: list["Bootstrap"] = field(default_factory=list)

    def all_params(self) -> dict[str, Param]:
        res = dict(BUILTIN)
        for inc in self.includes:
            res.update(inc.all_params())
        res.update({p.name: p for p in self.params})
        return res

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


def dest_rel(rel: Path, values: t.Mapping[str, str], where: str) -> Path:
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


# -- describe, plan, apply --------------------------------------------------


@dataclass
class Described:
    required: list[Param]  # to be given
    optional: list[Param]  # may be given, a default exists


def describe(b: Bootstrap) -> Described:
    params = b.all_params()
    used = used_names(b)
    unknown = sorted(n for n in used if n not in params)
    if unknown:
        raise UnknownPlaceholder(
            "not declared: " + ", ".join(f"@{n.upper()}@" for n in unknown)
        )
    values = Values(params, {})
    required: dict[str, Param] = {}
    optional: dict[str, Param] = {}
    for name in sorted(used):
        try:
            values[name]
            optional[name] = params[name]
        except Missing as miss:
            root = str(miss.args[0])
            key = root if root in params else name
            required[key] = params.get(key, Param(key))
            if key != name:
                optional[name] = params[name]
    return Described(list(required.values()), list(optional.values()))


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


def plan(b: Bootstrap, dest: Path, given: dict[str, str]) -> Plan:
    """Everything is read, rendered and checked here; nothing is written."""
    desc = describe(b)
    absent = [p.name for p in desc.required if p.name not in given]
    if absent:
        raise MissingParams(absent)
    values = Values(b.all_params(), given)
    dest = dest.resolve()
    files = []
    for rel, (src, _) in b.files().items():
        where = rel.as_posix()
        out = (dest / dest_rel(rel, _Rendered(values), where)).resolve()
        if not out.is_relative_to(dest):
            raise BootstrapError(f"{where}: renders outside the destination")
        if is_template(rel):
            content = render(src.read_text(), _Rendered(values), where)
            files.append(PlannedFile(out, content.encode()))
        else:
            files.append(PlannedFile(out, src.read_bytes()))
    return Plan(files)


class _Rendered(t.Mapping[str, str]):
    """`render` asks lower-case names; unknown ones are its error."""

    def __init__(self, values: Values):
        self._v = values

    def __getitem__(self, name: str) -> str:
        return self._v[name]

    def __iter__(self) -> t.Iterator[str]:
        return iter(())

    def __len__(self) -> int:
        return 0
