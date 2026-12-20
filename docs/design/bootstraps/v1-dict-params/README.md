> **Snapshot of 2026-12-20, kept for comparison.** The params here are a dict
> by name (`Values`); they were replaced by the static `Params` classes.
> Nothing in this directory is imported. The prototype still runs from here.

# Bootstraps 1.0

- **Status:** Draft, for the discussion in plan mode.
- **Package:** `py-bootstrap` (to be 1.0.0, no compatibility with 0.x).
- **Date:** 2026-12-19
- **Prototype:** [`prototype/`](prototype/), run by
  `uv run python docs/design/bootstraps/prototype/check.py` (24 checks) and
  `.../survey.py` (what the real bootstraps need). 24 checks since the
  review of 2026-12-20.

## Problem

The 0.x core is hard to extend and to customize:

- `--name` and `--description` are mandatory for every bootstrap. Of the 7
  bootstraps of the old ingots, 5 never use `@DESCRIPTION@` and one of them
  (`ingots-entity`) uses nothing but the name; the option is passed empty.
- A bootstrap is 40 lines of boilerplate (`__entry_point__.py` with
  `DESCRIPTION`, `BuildOperation`, `ExportOperation`), and every addon adds
  its own `BaseXxxBuildBootstrapOperation` only to inject version numbers.
- Templating is `str.format`: every brace of a workflow, a Makefile or a
  `pyproject.toml` is doubled (136 doubled braces in `ingots-package`), and
  an unfilled name is a `KeyError` in the middle of the run.
- A failed file is logged and the exit code is 0; an existing file is
  overwritten silently.
- The parser of the CLI imports every bootstrap of every package; a broken
  plugin breaks the commands of all others.
- `register` copies a directory into an installed package: the code of the
  package is replaced.
- The tool is made for a person at a terminal. An agent that needs to know
  what a bootstrap asks for has to read its source.

Three branches (`global-refactoring`, `new-templates`, `temp`) tried
parts of the fix. None is to be merged; they are the source of ideas
(domains and autodiscovery, descriptors, dry-run, `testing.py`, the matrix
check).

## Actors

| Actor | Wants |
| --- | --- |
| Author of a project | a skeleton of a library, an application, an addon from one command, with no questions it has no use for |
| Author of a bootstrap | to add a bootstrap by dropping a directory of templates; to share common files with others |
| Author of a domain (a plugin) | a set of bootstraps under one name, with the options common to them (a version pin of the framework) |
| AI agent | to learn what a bootstrap asks for without reading its source, to generate a skeleton and write the meaningful part alone |
| Maintainer of the tool | one place for the rules; plugin errors that do not break the others |

## Domain

- **Bootstrap**: a directory of files, the unit of generation. Id
  `domain/name`, the same everywhere (`py/library`, `ingots/entity`).
- **Domain**: the group of bootstraps of one package; the name of the
  `py_bootstrap` entry point. May declare the params common to its
  bootstraps.
- **Param**: a named value (`name`, `author`, `python`). Spelled in a
  template as `@NAME@`, in the CLI as `--name`, in Python as `name=`.
- **Descriptor**: the data of a bootstrap: the description, the params it
  declares, the bootstraps it includes. Read without running any template.
- **Plan**: the list of files with their final content, built before one is
  written. The dry run prints it, the build writes it.

## Stories

| # | Actor | Story | When |
| --- | --- | --- | --- |
| 1 | author | `bootstrap build ingots/entity --name order` asks for the name alone | now |
| 2 | author | a mistake (an unknown placeholder, a bad name, an existing file) stops the run before anything is written, with the place of the mistake | now |
| 3 | author | `--dry-run` shows the files that would be written | now |
| 4 | author | `author` and `author_email` come from `git config` | now |
| 5 | bootstrap author | a directory with templates is a bootstrap; no code | now |
| 6 | bootstrap author | `py/library` is `py/kit` plus its own files (`INCLUDES`) | now |
| 7 | domain author | `PARAMS` of a domain are shared by its bootstraps | now |
| 8 | domain author | a broken bootstrap is reported and skipped; the others work | now |
| 9 | domain author | a domain offers some of its bootstraps, not the whole tree (the old "switch") | now |
| 10 | agent | `describe ingots/entity --json` lists params, defaults, files | now |
| 11 | agent | `py_bootstrap.build("ingots/entity", dest, name="order")` | now |
| 12 | bootstrap author | `py_bootstrap.testing` checks a bootstrap in one call | now |
| 12a | bootstrap author | `build ./dir` builds a directory as a bootstrap, with no install | now |
| 13 | author | a partial bootstrap overlays an existing repository (a kit upgrade) | later |
| 14 | author | `bootstrap update` re-applies a bootstrap on a skeleton with a 3-way merge | later |

## Rules and examples

Every rule below has a check in the prototype (`check.py`) unless it is
marked as a decision with no code.

### Placeholders

- A placeholder is `@NAME@`: upper case, digits and `_`, begins with a
  letter. Anything else with an `@` is text: `@property`, `me@example.com`,
  `$@`, `@echo`, `@a@`.
- `@@` is a literal `@` (`@@X@@` renders `@X@` and is not a placeholder).
- An unknown placeholder is an error with the place: `a.txt:2: unknown
  placeholder @X@`. Nothing is written.
- Braces are ordinary text: a GitHub Actions expression, a `pyproject.toml`
  and a Makefile need no escaping at all.
- Only files named `*.tmpl` are rendered, the suffix is stripped. Other
  files are copied as bytes. A file that must end in `.tmpl` is `*.tmpl.tmpl`.
- File and directory names are rendered too: `@PYTHON_NAME@/__init__.py.tmpl`.
- A name beginning with `dot-` is written with a leading dot:
  `dot-gitignore` is `.gitignore`, `dot-github/` is `.github/`. This replaces
  the `{empty}` trick; a bare dotfile in a bootstrap is no longer swallowed by
  the tooling of this repository because it has no dot.
- A rendered path that leaves the destination (`--where ../up`) is an error.

A scan of 4000+ files (the kit, `ingots-current`, `py-bootstrap`,
`old-ingots-libs`, `ingots`, `ingot-auth`, `ingot-mail`) found no
`@[A-Z][A-Z0-9_]*@` outside the placeholders themselves. `@@` is met only in
generated `*_pb2.py`, which are not templates. The one theoretical clash,
a matrix multiplication without spaces (`A@B@C`), is an error and not a
silent change, and is escaped by `@@`. The `{}` syntax of 0.x costs
136 escapes in one template; `@` costs none.

### Params

- **The params of `build` are the placeholders the templates use.** A bootstrap
  whose files use only `@NAME@` has one required option. `survey.py` over the
  real bootstraps:

  ```
  ingots-entity     requires [name]
  ingots-component  requires [name]
  ingots-operation  requires [name]
  ingots-command    requires [name]   optional [description]
  application       requires [name]   optional [date_today, description, python_*]
  package           requires [name]   optional [author, author_email, repo, ...]
  ```

  No bootstrap in the survey requires anything but the name; the 0.x tool
  required the description of all.
- A param is **required** only if it has no default and cannot be derived.
  Every other param is an option with a default.
- A placeholder that is neither built in nor declared is an error when the
  bootstrap is loaded (`describe`), not at the first build: a typo
  (`@CLASS_NAEM@`) is found by `bootstrap describe`, and by the test of the
  bootstrap.
- A declared param that no template uses is not an option.
- A default may be derived from others; a cycle is an error.
- A value is checked by the `pattern` of its param. The `name` is checked
  before it is used in a path: `../../etc` is refused.

Built in: `name`, and derived from it `python_name`, `hyphen_name`,
`upper_name`, `class_name`, `title`; `description` (empty); `author` and
`author_email` (from `git config`, required if it has none); `year`;
`python` (default `3.13`), `python_major`, `python_minor`.

### Descriptor and domain

The descriptor is the `__init__.py` of the bootstrap directory:

```python
DESCRIPTION = "Component of an ingot"
PARAMS = []           # only what is not built in
INCLUDES = []         # ids of other bootstraps
```

`__init__.py` is not copied. A domain package has the same file one level
up, with `PARAMS` common to its bootstraps and an optional list of the
bootstraps it offers (see the switch below).

The domain of an addon of the ingots, in full:

```python
# ingots/py_bootstrap/__init__.py
from py_bootstrap import Param, pin

PARAMS = [Param("ingots", pin("ingots"))]  # '>=1.2.3,<1.3'
```

`pin(dist)` is a helper of the core (`proto.pin`, 4 checks): the default
of a param, the range of the installed distribution: `1.2.3` gives
`>=1.2.3,<1.3`, `0.11.0` gives `>=0.11.0,<0.12`; a pre-release is cut
off, a version that is no release is a missing value. The option
`--ingots` wins over it.

Nothing else: `ingots/entity/` holds `__init__.py` with a description and the
templates. The `BaseXxxBuildBootstrapOperation` of every addon is gone.

### Composition

- `INCLUDES = ["py/kit"]` takes all the files and params of the included
  bootstrap. Paths are merged. A file of the including bootstrap wins over
  the included one; two includes with one path, and no file of the includer
  there, is an error.
- `py/library = py/kit + package`; `ingots/addon = py/library + project.py,
  settings/, testing/`.
- A cycle of `INCLUDES` is an error.

### Safety

- The exit code is not 0 if anything failed.
- An existing file is an error, listed whole. `--force` overwrites,
  `--skip-existing` keeps the existing ones (the rule of a partial overlay).
- The plan is built before the first write; a failure leaves the destination
  untouched. The dry run is the plan, printed.
- A plugin is loaded when it is the target, not when the parser is built.

### The switch

The old `ENABLED_TEMPLATES` was a deliberate list: a package offered some of
its bootstraps, not the whole tree. In 1.0:

- a domain finds its bootstraps by the directories that have an
  `__init__.py` with a `DESCRIPTION` and whose name matches `^[a-z]\w*$`;
- `__all__` in the domain `__init__.py`, if present, is the list offered;
  the rest are hidden but may be included by others (a base that is not to be
  built on its own);
- a name that begins with `_` is private by the same rule.

This is a decision with no code in the prototype. A user of a package
switching a bootstrap off was never needed (the review of 2026-12-20), so
it is not a setting.

## Flows

### The CLI

Functions first, bootstraps below them: the functions are a closed set, the
bootstraps are open (a plugin must not clash with `build`), the options
`--dest`, `--force`, `--dry-run` belong to the function.

```
bootstrap [--verbosity LEVEL] build [--dest DIR] [--force] [--dry-run]
          <bootstrap> [<params>]
```

`<bootstrap>` is a reference, `<params>` are the options of that bootstrap
(`--name order`). A reference is an id or a path, as with `pip install`:

```
bootstrap build py/library --name x       # an id: an installed domain
bootstrap build ./my-bootstrap --name x   # a path: a directory
```

**A path is a reference that begins with `./`, `../`, `/` or `~`; any other
reference is an id.** The file system is not probed to decide it, so
`py/library` is never taken for a directory, and a directory in the current
folder never shadows an installed bootstrap.

> **For agents.** `./bootstraps/<name>` is a path: the directory
> `bootstraps/<name>` is the bootstrap itself (its `__init__.py` is the
> descriptor, the rest are its files). It is not an id, not a domain and
> not a directory of bootstraps; its id is its directory name. It has no
> domain, so no domain `PARAMS` (it declares its own, `pin()` included).
> Its `INCLUDES` are ids of installed bootstraps (`py/kit`) or paths
> relative to it (`../common`). Tests of the tool use it for fixtures; no
> code may treat it as `bootstraps/<name>` of a domain.

A bootstrap is tried with no install and no change of an installed package;
this is the place of `register`.

`bootstrap build <reference> --help` shows the params of that bootstrap:
the usage with the options of `build` and the params of the target, its
description, the required params marked, the optional ones with their
default or how it is derived ("from name", "from git config", "installed
`ingots`, the next minor"), and the number of files. The data is that of
`plan.describe`, the same as `describe --json` gives later.
`bootstrap build --help` without a reference shows the static part and the
line "params depend on the bootstrap: `bootstrap build <bootstrap> --help`".
A bootstrap that cannot be loaded prints the reason and exits with 1.

The commands are the slices; each is its own commit. The first is `build`;
after it `list`, `describe` and `export` (the shapes of the first two are in
the story table, `--json` for both), in this order unless told otherwise.

Two phases of parsing:

1. the function and the id are read (`build ingots/entity`), the entry
   points are listed without importing them, only the domain of the id is
   loaded, then the bootstrap;
2. the params of that bootstrap are added to the parser, and the rest of
   the line is parsed.

`bootstrap build ingots/entity --help` shows the params of that one
bootstrap. A broken plugin breaks its own commands, and `list` (later) prints it as
broken, with the reason.

### Build

```
resolve id -> load descriptor -> collect files (INCLUDES) -> check the
placeholders against the params -> read the values (options, git config,
defaults) -> check them -> render all files and paths -> check the paths ->
the plan -> (dry run: print) -> check the destination -> write
```

The first failure stops the run with its file and line.

### Agent

`describe --json` and the Python API give the same data:

```json
{"id": "ingots/entity", "description": "...",
 "required": [{"name": "name", "help": "kebab or snake case"}],
 "optional": [{"name": "class_name", "default": "from name"}],
 "files": ["@PYTHON_NAME@.py"]}
```

The agent calls `describe`, then `build`, and writes the meaningful part
alone, instead of generating the skeleton token by token.

## API sketch

The shapes are in `prototype/proto.py` and run.

```python
@dataclass(frozen=True)
class Param:
    name: str                  # snake case: @AUTHOR_EMAIL@, --author-email
    default: str | Callable[[Values], str] | None = None   # None: required
    pattern: str = ""
    help: str = ""

def describe(bootstrap) -> Described         # required, optional
def make_plan(bootstrap, dest, given) -> Plan  # nothing is written
def apply_plan(plan, on_conflict=OnConflict.ERROR) -> None
```

The classes of the model (`Param`, `Bootstrap`, `SourceFile`, `Plan`,
`PlannedFile`, `Described`) are frozen data and have no logic; the logic is
in module functions. `Values` is the one class with behaviour: it is a lazy
mapping. (The prototype keeps `Plan.apply` for brevity; the package does not.)

Public, in `py_bootstrap`:

```python
py_bootstrap.build("ingots/entity", dest, name="order", dry_run=False)
py_bootstrap.describe("ingots/entity") -> dict
py_bootstrap.list_bootstraps() -> list[str]
py_bootstrap.testing.BaseBootstrapTestCase   # builds each bootstrap of a domain
```

`py_bootstrap.testing` builds every bootstrap of a package into a temporary
directory and fails on any plan error: the test of a domain is three lines.

## Threats

| Threat | Answer |
| --- | --- |
| A value leads a path out of the destination (`--name ../../x`) | the `name` pattern; a rendered path outside the destination is an error (checked) |
| A template overwrites the files of the user | an existing file is an error unless `--force` (checked) |
| A plugin runs code while the parser is built | a plugin is imported only when it is the target; `list` reads the entry point names |
| A plugin on the path clashes with a built-in id | the domain name is the entry point name, unique by its package; a clash of two packages is an error naming both |
| A template renders a secret from the environment | templates see only the declared params; none reads the environment but `git config` for `author` |
| The `@` of a `.tmpl` of a user is read as a placeholder | strict error with the place, `@@` to escape |

## Pre-mortem

- **The params derived from templates are too clever.** An author adds a
  placeholder and gets a new required option without a thought. Mitigation:
  `describe` is in the test of the bootstrap, and a new required option is
  seen in the test diff.
- **`@NAME@` in a file that is not meant to be rendered.** It is rendered only
  in `*.tmpl`; the rest is bytes.
- **A domain of a plugin is slow to load.** Only the target is imported.
- **`INCLUDES` hides a clash.** Two includes with one path are an error
  naming both, and the includer settles it by owning the file.
- **The kit template drifts from the tool.** The kit templates are not
  copied into `py-bootstrap`: `claude-kit` is a domain of its own, built on
  the bootstraps `py/*` by `INCLUDES`, and its templates are generated by
  the tool (see the decisions).
- **A 3-way merge (`update`) is promised and not built.** It is marked later.

## Alternatives

- **Bootstraps first, then functions** (`bootstrap ingots/entity build`): the
  options of a function are declared once per bootstrap; a plugin may clash
  with a function; `list` has no place. Worth it only if a bootstrap gets its
  own verbs, which we do not want.
- **Two positionals** (`bootstrap build ingots entity`): the id is two words
  in the CLI and one everywhere else.
- **`{name}`** as in 0.x: braces are the most common character in the files
  we generate. **`{{ name }}` (Jinja)**: a dependency and an engine with
  logic; we do not want logic in templates. **`$NAME`** (`string.Template`):
  clashes with shell and Makefile variables. **`%NAME%`**: clashes with
  Windows variables and Python formatting. **`<NAME>`**: clashes with
  markup. `@NAME@` with `@@` is what the kit already uses.
- **Keep `register`.** It replaces the code of an installed package. A
  bootstrap is tried by `build ./dir`, with no change to the package.
- **Merge one of the three branches.** Each has a part; none is complete;
  the core is rewritten around the descriptor and the plan, the parts of the
  branches (`testing.py`, `-v`, the cache of discovery) move over.
- **A template engine with logic** (conditions, loops). Not needed by any of
  the real bootstraps; a bootstrap that needs a condition is two bootstraps
  and `INCLUDES`.

## Decisions of the review (2026-12-20)

1. The user of a package never switches a bootstrap off: only the list of
   the domain (`__all__`, `_`).
2. A directory is built as `build ./dir` (a path as the reference, no
   `--src`, no `build-local`, no search order): in 1.0.
3. The descriptor is Python (`__init__.py`), no dependency for a file format.
4. An id is always `domain/name`.
5. `pin()` is in the prototype and a helper of the core.
6. The kit templates are ours: `claude-kit` becomes a domain (`kit/...`)
   that includes the generic bootstraps `py/*` and adds its own templates,
   and its own templates are generated by the tool. So `py-bootstrap` holds
   the generic skeleton of Python, not the agents and the routine of the
   kit, and nothing private becomes public.

## Open questions

1. **What stays generic in `py/*`.** The proposal: `py/kit` is the common
   layer of a Python project (Makefile, `scripts/`, workflows,
   `changelog.d`, `pyproject`), `py/library` and `py/application` add the
   package; the agent files (`.claude/`) are in the domain of `claude-kit`.
   Where exactly the border runs is decided in slice 4, with the kit at hand.

## Slices

The way of work of every slice, set by the user:

1. the code as the interfaces alone: signatures, types, docstrings,
   `NotImplementedError`; **the user reviews the API** before any test;
2. `tester` writes the tests from the stories and the interfaces;
3. `reviewer` reviews the tests;
4. `coder` makes them green;
5. `reviewer` reviews the change; the commit is of the user's approval.

Each command is a slice, and each slice is a commit of its own.

1. **Core and `build`**: `Param`, `Values`, `render`, `describe`, `plan`,
   the discovery of domains, the two-phase CLI with `--verbosity` and
   `--dest --force --dry-run`; the built-in bootstraps of 0.x move to
   `py/` in the new syntax; `register`, `ENABLED_TEMPLATES` and the old
   core are removed.
2. **`list`** (`--json`).
3. **`describe`** (`--json`).
4. **`export`**.
5. **Composition**: `INCLUDES`, domain `PARAMS`, `pin()`, `__all__`.
6. **Built-ins on the kit template**: `py/kit`, `py/library`,
   `py/application`, `dev/bootstrap`; `check_matrix` of the branch
   `new-templates` moves to the kit.
7. **For agents**: the Python API, `py_bootstrap.testing`, the docs, a
   skill in `claude-kit` ("generate skeletons through `bootstrap`").
8. **Release 1.0.0**; then `claude-kit` as a domain, and the domain
   `ingots` in `ingots-libs` (`addon`, `entity`, `operation`, ...) by the
   layout of `ingot-mail`.
