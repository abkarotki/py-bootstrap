"""Tests of the bootstraps of a domain: for the author of a domain.

`BootstrapContractMixin` checks every bootstrap of a domain against the
contract of the framework; `check` and `check_bootstrap` are the same for
one bootstrap, with no `unittest`; `built` gives a built tree to check its
content. `bootstrap test` is the same contract on the command line. Only
the standard library is used, and nothing is written outside a temporary
directory.
"""

from __future__ import annotations

import tempfile
import typing as t
import unittest
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

from py_bootstrap.bootstrap import Bootstrap, compose_params, unmatched_excludes
from py_bootstrap.discovery import (
    canonical_id,
    find_domains,
    list_bootstraps,
    load,
)
from py_bootstrap.errors import (
    BootstrapError,
    InvalidParamError,
    MissingValueError,
    UnknownPlaceholderError,
)
from py_bootstrap.params import Params, check_value
from py_bootstrap.plan import apply_plan, diagnose, make_plan

__all__ = ["BootstrapContractMixin", "built", "check", "check_bootstrap"]


def check(
    reference: str | Path, params: Mapping[str, str] | None = None
) -> tuple[str, ...]:
    """Check one bootstrap against the contract; return its problems.

    `reference` is an id or a path, as for `build`. It loads the bootstrap
    (a `BootstrapError` of the load is the one problem it returns) and
    gives the rest to `check_bootstrap`. A path that is a file is the same
    one line. It never raises for a fault of the bootstrap.
    """
    try:
        bootstrap = load(reference)
    except BootstrapError as error:
        return (str(error),)
    return check_bootstrap(bootstrap, params)


def check_bootstrap(
    bootstrap: Bootstrap, params: Mapping[str, str] | None = None
) -> tuple[str, ...]:
    """Check a loaded bootstrap against the contract; return its problems.

    One line per problem, an empty tuple for a good bootstrap:

    1. `diagnose` is empty: no placeholder that is not declared, no param
       of its own class that no file uses; the same for each include,
       recursively: its placeholders are checked against the composed
       class of the bootstrap checked (the one `build` uses), its own
       params against its own class;
    2. the default of every `Param` matches its own `pattern`; a default
       function is run with `params`, and one that cannot be derived is
       left to step 3;
    3. every pattern of `EXCLUDE` matches a file of its own bootstrap, the
       same for each include;
    4. a `build` into an empty temporary directory with `params` succeeds
       and leaves nothing behind.

    `params` are the values of the required params by name. It never
    raises for a fault of the bootstrap.
    """
    given = dict(params or {})
    try:
        composed = compose_params(bootstrap)
    except Exception as error:  # the one line; the steps need the class
        return (_describe_error(bootstrap.id, error),)
    problems, readable = _check_diagnosis(bootstrap, composed)
    problems += _run_step(bootstrap, _check_defaults, composed, given)
    problems += _run_step(bootstrap, _check_excludes, composed, given)
    if readable:  # else the build meets the same fault, from the root
        problems += _run_step(bootstrap, _check_build, composed, given)
    return tuple(dict.fromkeys(problems))


@contextmanager
def built(
    reference: str | Path, params: Mapping[str, str] | None = None
) -> Iterator[Path]:
    """Build a bootstrap into a temporary directory and give its path.

    The directory is removed on exit, also on an exception. A `BootstrapError`
    of the build is raised as it is. For the author who checks the content
    of the result (names, files) on top of the contract.
    """
    bootstrap = load(reference)
    with tempfile.TemporaryDirectory(prefix="py-bootstrap-") as name:
        _build_into(bootstrap, Path(name), dict(params or {}))
        yield Path(name)


def _build_into(
    bootstrap: Bootstrap, dest: Path, given: Mapping[str, str]
) -> None:
    apply_plan(make_plan(bootstrap, dest, given))


def _describe_error(bootstrap_id: str, error: Exception) -> str:
    """The line of a fault of the bootstrap `bootstrap_id`, which it
    begins with: a `BootstrapError` is its message, any other exception
    `<Type>: <message>`."""
    if isinstance(error, BootstrapError):
        text = str(error)
    else:
        text = f"{type(error).__name__}: {error}"
    if text.startswith(f"{bootstrap_id}: "):
        return text
    return f"{bootstrap_id}: {text}"


def _run_step(
    bootstrap: Bootstrap,
    step: Callable[[Bootstrap, type[Params], Mapping[str, str]], list[str]],
    composed: type[Params],
    given: Mapping[str, str],
) -> list[str]:
    try:
        return step(bootstrap, composed, given)
    except Exception as error:  # a fault of the bootstrap, a problem
        return [_describe_error(bootstrap.id, error)]


def _list_chain(bootstrap: Bootstrap) -> list[Bootstrap]:
    """The bootstrap and its includes, recursively, each one once (a
    diamond is one include)."""
    found: dict[tuple[str, Path], Bootstrap] = {}

    def walk(node: Bootstrap) -> None:
        if (node.id, node.root) in found:
            return
        found[(node.id, node.root)] = node
        for include in node.includes:
            walk(include)

    walk(bootstrap)
    return list(found.values())


def _check_diagnosis(
    bootstrap: Bootstrap, composed: type[Params]
) -> tuple[list[str], bool]:
    """Step 1: the placeholders of each bootstrap of the chain against the
    class `build` uses, its own params against its own class. The second
    value is `False` when a file could not be read (the build meets it
    too)."""
    chain = _list_chain(bootstrap)
    problems: list[str] = []
    readable = True
    for node in chain:
        alone = replace(node, includes=(), params=composed, domain_params=None)
        try:
            unknown = diagnose(alone).unknown
        except Exception as error:
            problems.append(_describe_error(node.id, error))
            readable = False
            continue
        problems += [
            f"{node.id}: @{name.upper()}@ is used and not declared"
            for name in unknown
        ]
    if not readable:
        return problems, False
    for node in chain:
        # every file of the chain was read above, so this cannot fail
        problems += [
            f"{node.id}: {name} is declared and no file uses it"
            for name in diagnose(node).unused_own
        ]
    return problems, True


def _check_excludes(
    bootstrap: Bootstrap, composed: type[Params], given: Mapping[str, str]
) -> list[str]:
    """Step 2a: every pattern of `EXCLUDE`, of each bootstrap of the chain,
    matches a file of it."""
    return [
        f"{node.id}: EXCLUDE {pattern!r} matches no file"
        for node in _list_chain(bootstrap)
        for pattern in unmatched_excludes(node)
    ]


def _check_defaults(
    bootstrap: Bootstrap, composed: type[Params], given: Mapping[str, str]
) -> list[str]:
    """Step 2: the default of every `Param` matches its own pattern."""
    options = composed.options()
    values = composed(
        {name: value for name, value in given.items() if name in options}
    )
    problems = []
    for name, param in options.items():
        default = param.default
        if default is None:
            continue
        if callable(default):
            try:
                value = default(values)
            except (MissingValueError, InvalidParamError):
                continue  # not derivable from the given: the build says so
            except Exception as error:
                problems.append(
                    f"{bootstrap.id}: default {name}: "
                    f"{type(error).__name__}: {error}"
                )
                continue
        else:
            value = default
        try:
            check_value(param, value)
        except InvalidParamError as error:
            problems.append(f"{bootstrap.id}: default {error}")
    return problems


def _check_build(
    bootstrap: Bootstrap, composed: type[Params], given: Mapping[str, str]
) -> list[str]:
    """Step 3: a build into an empty temporary directory succeeds. A
    placeholder that is not declared is the line of step 1."""
    with tempfile.TemporaryDirectory(prefix="py-bootstrap-") as name:
        try:
            _build_into(bootstrap, Path(name), given)
        except UnknownPlaceholderError:
            return []
    return []


if t.TYPE_CHECKING:
    _TestCaseBase = unittest.TestCase
else:
    # A mixin must not be a `TestCase` itself: `unittest` (and pytest)
    # would collect it on its own. The checker still sees `self.subTest`.
    _TestCaseBase = object


class BootstrapContractMixin(_TestCaseBase):
    """The contract of every bootstrap of `DOMAIN`, in one test.

    A mixin, not a `TestCase`: it is collected only as part of the class of
    the author, and never on its own. Mix it into a `TestCase` and set
    `DOMAIN`, and `PARAMS` if a bootstrap has required params::

        class TestIngots(BootstrapContractMixin, unittest.TestCase):
            DOMAIN = "ingots"
            PARAMS = {"ingots/entity": {"name": "order"}}

    `test_bootstraps` runs a `subTest` per bootstrap that `list_bootstraps`
    shows for the domain, so one failure does not hide the others. A
    bootstrap shown broken, and a domain that failed whole, is a failure
    with its reason; the others go to `check` with their `PARAMS`. A
    bootstrap that `__all__` hides is checked as an include of the ones
    that include it. A key of `PARAMS` that is no bootstrap the domain
    offers is a failure, and so is a class that mixes it in with no
    `DOMAIN`; an empty domain, or one that is not installed, is a failure
    that names it.
    """

    DOMAIN: t.ClassVar[str]
    """The name of the domain (its entry point)."""

    PARAMS: t.ClassVar[Mapping[str, Mapping[str, str]]] = {}
    """The values of the required params, by the id of the bootstrap."""

    def test_bootstraps(self) -> None:
        """Every bootstrap of the domain passes `check`; the domain has at
        least one (an empty domain is a failure: it is almost always a
        wrong `DOMAIN`)."""
        domain = getattr(type(self), "DOMAIN", None)
        if not domain:
            self.fail("set DOMAIN, the name of the domain to test")
        listed = [
            item
            for item in list_bootstraps()
            if item.id == domain or item.id.startswith(f"{domain}/")
        ]
        if not listed:
            if domain in find_domains():
                self.fail(f"the domain {domain!r} has no bootstrap")
            self.fail(f"the domain {domain!r} is not installed")
        ids = {item.id for item in listed}
        params = {
            canonical_id(key): value for key, value in self.PARAMS.items()
        }
        for key in self.PARAMS:
            if canonical_id(key) not in ids:
                with self.subTest(params=key):
                    self.fail(
                        f"PARAMS names {key!r}, which is no bootstrap of "
                        f"the domain {domain!r} (one that __all__ hides "
                        "is not tested on its own)"
                    )
        for item in listed:
            with self.subTest(bootstrap=item.id):
                if item.reason is not None:
                    self.fail(f"{item.id}: {item.reason}")
                problems = check(item.id, params.get(item.id))
                if problems:
                    self.fail("\n".join(problems))
