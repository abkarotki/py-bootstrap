# Bootstraps 1.0

- **Status:** Accepted by the user, 2026-12-20; slices 1 to 5 (core and `build`, `list`, `describe`, `export`, composition) are implemented.
- **Package:** `py-bootstrap` (to be 1.0.0, no compatibility with 0.x).
- **Date:** 2026-12-19
- **Prototype:** [`prototype/`](prototype/), run by
  `uv run python docs/design/bootstraps/prototype/check.py` (50 checks) and
  `.../survey.py` (what the real bootstraps need). The first variant, with
  the params as a dict, is kept in [`v1-dict-params/`](v1-dict-params/)
  (24 checks).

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
  `domain/name`, the same everywhere (`py/library`, `ingots/entity`); the
  name has hyphens where the package has underscores (`ingots/op-policy`
  for the package `op_policy`), and both spellings are read.
- **Domain**: the group of bootstraps of one package; the name of the
  `py_bootstrap` entry point. May declare the params common to its
  bootstraps.
- **Params**: a class; each attribute is a param (`name`, `author`,
  `python`), spelled in a template as `@NAME@`, in the CLI as `--name`, in
  Python as `params.name`. A `Param` is an option, a `@computed` method is a
  derived value and is not an option.
- **Descriptor**: the `__init__.py` of a bootstrap: the description, its
  `Params` class, the bootstraps it includes. Read without running any
  template.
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
| 7 | domain author | the `Params` class of a domain is shared by its bootstraps | now |
| 8 | domain author | a broken bootstrap is reported and skipped; the others work | now |
| 8a | author, agent | `bootstrap list` shows the installed bootstraps with their descriptions, a broken one with its reason; `--output json` for a program | now |
| 9 | domain author | a domain offers some of its bootstraps, not the whole tree (the old "switch") | now |
| 10 | agent | `describe ingots/entity --output json` lists params, defaults, files | now |
| 11 | agent | `py_bootstrap.build("ingots/entity", dest, name="order")` | now |
| 12 | bootstrap author | `py_bootstrap.testing` checks a bootstrap in one call | now |
| 12b | bootstrap author | `diagnose` compares the params a bootstrap declares with the placeholders its templates use | now |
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
- An unknown placeholder is an error with the place: `a.txt.tmpl:2:
  unknown placeholder @X@`. Nothing is written.
- Braces are ordinary text: a GitHub Actions expression, a `pyproject.toml`
  and a Makefile need no escaping at all.
- Only files named `*.tmpl` are rendered, the suffix is stripped. Other
  files are copied as bytes. A file that must end in `.tmpl` is `*.tmpl.tmpl`.
- File and directory names are rendered too: `@PYTHON_NAME@/__init__.py.tmpl`.
- A name beginning with `dot-` is written with a leading dot:
  `dot-gitignore` is `.gitignore`, `dot-github/` is `.github/`. This replaces
  the `{empty}` trick; a bare dotfile in a bootstrap is no longer swallowed by
  the tooling of this repository because it has no dot.
- A rendered path that leaves the destination (`--where ../up`) is an error; an absolute rendered path inside `dest`
  stays a `DestinationError`.

A scan of 4000+ files (the kit, `ingots-current`, `py-bootstrap`,
`old-ingots-libs`, `ingots`, `ingot-auth`, `ingot-mail`) found no
`@[A-Z][A-Z0-9_]*@` outside the placeholders themselves. `@@` is met only in
generated `*_pb2.py`, which are not templates. The one theoretical clash,
a matrix multiplication without spaces (`A@B@C`), is an error and not a
silent change, and is escaped by `@@`. The `{}` syntax of 0.x costs
136 escapes in one template; `@` costs none.

### Params

The params of a bootstrap are a class. An attribute is a param; the class
is the one place where they are declared, composed and checked.

```python
class NameParams(Params):
    name = Param(pattern=NAME, cli_help="kebab or snake case")   # an option

    @computed                                                # derived
    def python_name(self) -> str:
        return "_".join(words(self.name))
```

- A `Param` is an **option** of the CLI and of `build(...)`: given, else its
  `default` (a constant or a function of the params), else required. A
  default that cannot be derived (`git config` has no `user.name`, the
  distribution has no release version) makes it required.
- A `@computed` method is a **derived value**: lazy, cached, typed (`self`
  is the class, mypy checks what it reads), not an option and not to be
  given. Whoever needs to override one declares a `Param` with a default.
  A subclass overrides a `Param` or a `@computed` as any attribute. A
  `@computed` or a default function must return a `str`: anything else is a
  `BootstrapError` naming the param and the type, not a traceback.
- Values are read on use. A `@computed` that no template uses is not run;
  one that is used and reads a `Param` brings that `Param` (`@PYTHON_VERSION_MINOR@`
  brings `python`; `@CLASS_NAME@` makes `name` required).
- **The params of `build` are those the templates use**, directly or through
  a `@computed`. A bootstrap whose files use only `@CLASS_NAME@` has one
  required option, `name`. A declared `Param` that nothing uses is not an
  option, and giving it is an error (`UnknownParam`).
- A value is checked by the `pattern` of its `Param` twice, as a whole-value
  match: by `Params.check_value` when it is read (the API and the
  defaults), and by the CLI as the `type` of the option
  (`partial(regexp_validator, param.pattern)`), so a bad `--name` is a
  usage error (exit 2) before any plan. `--help` and `describe` show the pattern, so an
  agent sees the limit before it writes the line. The `name` is checked
  before it is used in a path: `../../etc` is refused.
- A default may read other params; a cycle is an error.
- **Deprecated.** `Param(..., deprecated="use @NEW@")` and
  `@computed(deprecated="use @NEW@")` (a `@computed` stays valid with no
  call) mark a value kept for the includers: the values of an includee are
  the API of the bootstraps that include it, and a rename needs a release
  where both names live. The reason is a non-empty `str` that names the replacement: it is what the
  author of an includer reads. Anything else is a `BootstrapError` naming
  the attribute, raised when the class body is built (`__set_name__` of a
  `Param`, the decoration of a `@computed`), which a load reports as a
  broken bootstrap. `@computed` is bare or called with `deprecated=`; a
  call with nothing is a `TypeError`. There is no removal version: when a
  name goes is the business of the release notes and of the maintainers.
  The marker changes three things and nothing else (the value is read,
  derived and checked as any other):
  - `diagnose` does not report it as declared and unused (see Diagnose);
    a value that only a deprecated one reads is still unused, if unmarked;
  - a build whose files (paths, templates, `NEXT_STEPS`) **name** it as a
    placeholder gets one warning for it: `@NAME@ is deprecated: <reason>`
    (the name upper-case as written), in `Plan.warnings`, sorted by the
    attribute name. Only the placeholders count, not what a default or a
    `@computed` reads: the includee's own values may read an old one
    without warning its own build, and a default that did not run warns
    of nothing. `make_plan` also writes each to the logger of the package
    at WARNING (`get_logger().warning`), so it shows wherever a plan is
    made: `bootstrap build` (stderr, `WARNING: ...`), `bootstrap test`,
    `check` and the contract test of a domain, none of which fail on it.
    The log is the one channel: `build` prints nothing of its own on
    stdout for them. A deprecated name may live as long as its users need
    it: nothing in the tool ends it;
  - `describe` and `--help` (of `build` and of `test`) mark a deprecated
    `Param`, with ` (deprecated: <reason>)` after the other notes of its
    help line (a `@computed` is not an option and is in neither); `describe`
    gives `"deprecated": null` or the reason, the last key of each entry,
    and the text line ends with `(deprecated: <reason>)` after its other
    note.
  A deprecated `Param` that no file reads is not an option, as any
  unused `Param`: giving it is `UnknownParamError`.
- `Params` has two modes. **Strict** (the build): a value that cannot be
  derived raises. **Silent** (`describe`, `diagnose`): it is `UNDEFINED`, a
  `str` that lets a `@computed` go on, its root param is noted as
  required, and every read is recorded. So a `@computed` that reads two
  options shows both, and the first missing value hides nothing.
- `Params` knows nothing of argparse; the CLI adapter reads the declared
  `Param`s of the class (`Params.options()`) and builds the options.

`survey.py` over the real bootstraps (with no `git config`, so the two
author fields of `package` are required):

```
ingots-entity     requires [name]
ingots-component  requires [name]
ingots-operation  requires [name]
ingots-command    requires [name]   optional [description]
application       requires [name]   optional [date_today, description, python]
package           requires [author, author_email, name]   optional [...]
```

No bootstrap requires anything but the name, and the author where `git
config` is empty; the 0.x tool required the description of all.

**The core has one mixin**: `NameParams` (`name`; `python_name`,
`hyphen_name`, `upper_name`, `class_name`, `title` derived). The others
(`DescriptionParams`, `AuthorParams` from `git config`, `DateParams`,
`PythonVersionParams`, `RepoParams`) are written by the extensions, together
with the templates that use them: a mixin is born with its first user. The
prototype keeps them as an example of the shape. An entity has
`class Params(NameParams)`, a package adds its own mixins to the list.

### Diagnose

The self-diagnosis of a bootstrap, `diagnose(bootstrap)`, compares what the
class declares with what the files use:

- **used and not declared**: always an error; it is a typo (`@CLASS_NAEM@`);
  `describe` fails on it as well;
- **declared in the bootstrap's own `Params` class and not used**, directly
  or through a `@computed`: an error, unless it is marked `deprecated`
  (it is kept for the includers, so that no file of this bootstrap
  reads it is expected); an unmarked one stays an error, so a dead
  value is still caught;
- **inherited and not used**: allowed. `entity` has `NameParams` and never
  uses `title`.

The own class is the class body of the descriptor, so a descriptor always
has one (`class Params(NameParams): ...`), also when it is empty; a
descriptor that points straight at a shared mixin counts its attributes as
its own. `diagnose` takes the bootstrap alone; an include is diagnosed by its
own call, and `py_bootstrap.testing` makes that call for each include of the
bootstrap it checks, offered or hidden, and for every bootstrap of a domain.

What the class does not give: mypy cannot see the strings `@NAME@` of a
template. Static are the layout, the types of the attributes and the
IDE; the agreement of the templates with the class is the diagnosis in
the test.

### Descriptor and domain

The descriptor is the `__init__.py` of the bootstrap directory:

```python
# ingots/entity/__init__.py
from py_bootstrap.params import NameParams

DESCRIPTION = "Entity of an ingot"
INCLUDES = []         # ids (domain/name) of other bootstraps


class Params(NameParams): ...
```

`__init__.py` is not copied. A domain package has the same kind of file one
level up: the `Params` class common to its bootstraps and an optional
`__all__`, the list of the bootstraps it offers (see the switch below). The
domain class is mixed into the `Params` of every bootstrap of the domain
by the loader.

The domain of an addon of the ingots, in full:

```python
# ingots/py_bootstrap/__init__.py
from py_bootstrap import params


class Params(params.Params):
    ingots = params.Param(default=params.pin("ingots"))  # '>=1.2.3,<1.3'
```

`pin(dist)` is a helper of the core (`proto.pin`, 4 checks): the default
of a param, the range of the installed distribution: `1.2.3` gives
`>=1.2.3,<1.3`, `0.11.0` gives `>=0.11.0,<0.12`; a pre-release is cut
off; a version that is no release and a distribution that is not installed
are a `MissingValueError` that says which. The option
`--ingots` wins over it.

Nothing else: `ingots/entity/` holds `__init__.py` with a description and
the templates. The `BaseXxxBuildBootstrapOperation` of every addon is gone.

### Composition

- `INCLUDES = ["py/kit"]` takes all the files of the included bootstrap and
  its params. A **bootstrap of a domain** names its includes by id only,
  `domain/name`; a **bootstrap by a path** (the application's own, a
  fixture) names an id or a path relative to its directory (`../common`).
  A path in the `INCLUDES` of a domain bootstrap is a `BrokenBootstrapError`
  (a package never reaches into the file tree of the user). `INCLUDES` is a
  list or a tuple of `str`, else `BrokenBootstrapError`. An include is
  loaded with the target, nothing else is imported; a path include is not
  held to the name rule, so a `_common` directory can be included by a
  path. An include that lies inside the directory of any bootstrap of the
  chain above it, or that contains one of them (its files would be built
  twice, or a descriptor built as a file), is an `IncludeError`. A bootstrap
  reached along two ways by the same reference (the same id, or the same
  resolved path) is opened once per load, so its descriptor runs once and
  the two ways give one class; one directory reached by an id and by a path
  is two bootstraps and is opened twice, which does no harm. If an include fails to
  load, its own `BrokenBootstrapError` is raised with the id of the include
  and the chain in the message (`a -> b`).
- The effective `Params` are built recursively: `effective(b)` is the own
  class of `b`, then `effective(i)` of each include `i` in order, then the
  domain class of `b`. So the domain class of an included bootstrap
  (`py`, the version of Python) comes along with it. The own class is first,
  so it wins; a class that another in the list already inherits is dropped,
  so the order of the bases stays consistent. `INCLUDES` is written once, no
  second list of bases. A conflict of the bases that remains (a `TypeError`
  of the combined class) is a `BrokenBootstrapError` naming the includer, the
  includes whose classes are among the bases left in the conflict, and the
  domain if its class is one of them; an include that takes no part is not
  named. The domain class of the includer is named as the domain; the domain
  class of an include is named with that include. Any exception that a
  foreign `Params` raises while the combined class is made
  (`__init_subclass__`) is a `BrokenBootstrapError` too.
- Files are merged by path. A file of the including bootstrap wins over the
  included one; two includes with one path, and no file of the includer
  there, is an `IncludeError` naming the **owners** of the two files (the
  bootstraps they come from, not the direct includes) and the path. One file
  that reaches the includer along two ways (a diamond: B and C both include
  D) is the same file, not a clash: the test is the source, not the owner.
  If B overrides a file of D and C brings D's original, that is a clash,
  and the includer settles it by owning the file.
- `py/library = py/kit + package`; `ingots/addon = py/library + project.py,
  settings/, testing/`.
- A cycle of `INCLUDES` and an include that is no bootstrap are an
  `IncludeError`; the message holds the chain of ids closed at the first
  repeat (`a -> b -> a`). A cycle is found by the resolved directory, not by
  the id: two path bootstraps of one directory name are two bootstraps. The
  descriptor of an include is not copied, as the own
  one is not.

### Safety

- The exit code is not 0 if anything failed.
- An existing file is an error, listed whole. `--force` overwrites,
  `--skip-existing` keeps the existing ones (the rule of a partial overlay);
  the two exclude each other (a usage error).
- The plan is built before the first write; a failure leaves the destination
  untouched. The dry run is the plan, printed.
- A plugin is loaded when it is the target, not when the parser is built.

### Contracts of the core

What two implementers must not read differently (the review of the design
before slice 1, 2026-12-20):

- **Order of the errors of a plan:** an unknown placeholder (files in the
  sorted order of their paths, the first one with its line), an unknown
  given name, the missing params (all at once), an invalid value, a
  destination outside `dest`, two sources for one destination.
- **Reserved names:** a param cannot be called `dest`, `force`,
  `skip_existing`, `dry_run`, `verbosity`, `help`, `reference` or
  `on_conflict`; loading such a class is a `BrokenBootstrapError`.
- **One destination, one source:** two files that render to the same
  path (`a.txt` and `a.txt.tmpl`, `dot-x` and `.x`), a path under a part
  that is a file, or a part that renders to nothing are errors of the plan,
  before the first write.
- **Bytes and modes:** a file is read as bytes; a template as UTF-8, and
  one that is not is a `BootstrapError` with its path. Of the permission
  bits of the source only the executable one is kept (`PlannedFile.mode` is
  `0o755` for an executable source, else `0o644`; the umask applies as
  usual), for the scripts; the line ends are kept. A symlink to a file is
  copied as that file; a symlink to a directory in a bootstrap is a
  `BootstrapError` with its path (it is never silently dropped).
- **`git_config`** reads the configuration of the current directory; with
  no value, or no `git`, the value is missing (`UNDEFINED` in a silent
  `Params`).
- **Broken or absent:** a directory with no `__init__.py`, or a descriptor
  with no `DESCRIPTION`, is not a bootstrap (`UnknownBootstrapError`); a
  descriptor that raises on import, has no `Params` class, or a domain two
  packages claim, is a `BrokenBootstrapError` naming both. Loading a
  sibling of a broken bootstrap works.
- **`--dry-run`** prints the paths relative to `--dest`, sorted, one per
  line; it reports no conflict and fails on none. (`export` prints absolute
  paths, dry run or not: see "Export".)
- **`main`** returns 0 or 1; the exits of argparse (`--help`, a usage
  error) are its `SystemExit`, not intercepted.
- **`--help` of a bootstrap** shows the `cli_help` of each option and its
  pattern, and shows no value of a default (the required params are found by
  evaluating them, so a missing `git config` is an error here too). A
  derived default shows where it comes from, ` (default: git config
  user.name)`, or ` (default: derived)` for a function that does not say; a
  param that is required because its default cannot be derived here shows
  why, ` (required: git config user.name is not set)`.
- **Verbosity** is the level of the logging of the tool, a global option
  before the command: WARNING by default, `-v` or `--verbosity=1` is INFO,
  `-vv` or `--verbosity=2` is DEBUG (`--verbosity=0` is the default; more
  `v`s or a larger number are DEBUG too; a non-number is a usage error;
  a bare `--verbosity` has no meaning: argparse would take the command
  for its value). The tool logs through the logger of `py_bootstrap.log`
  to stderr as `LEVEL: message`: INFO what is loaded and what is written
  (a line per file), DEBUG the plan and the reading of the params. It is
  not part of the contract of `build`.

### The switch

The old `ENABLED_TEMPLATES` was a deliberate list: a package offered some of
its bootstraps, not the whole tree. In 1.0:

- a domain finds its bootstraps by the directories that have an
  `__init__.py` with a `DESCRIPTION` and whose name matches `^[a-z]\w*$`;
- `__all__` in the domain `__init__.py`, if present, is the list offered;
  the rest are hidden: `list` does not show them, and `build`, `describe`
  and `export` of a hidden id are `UnknownBootstrapError` ("not offered");
  but others may include them (a base that is not to be built on its own).
  A name of `__all__` with no bootstrap behind it is listed by `list` as
  broken, not skipped; an `__all__` that is not a list or a tuple of `str`
  is a `BrokenBootstrapError` of every bootstrap of the domain, and `list`
  shows every bootstrap of that domain as broken (so does a bad domain
  `Params`);
- a name that begins with `_` is not a bootstrap at all (it does not match
  the name rule): a directory for helpers, reachable only as a path of a
  bootstrap by a path.

This is a decision with no code in the prototype. A user of a package
switching a bootstrap off was never needed (the review of 2026-12-20), so
it is not a setting.

## Flows

### The CLI

Functions first, bootstraps below them: the functions are a closed set, the
bootstraps are open (a plugin must not clash with `build`), the options
`--dest`, `--force`, `--dry-run` belong to the function.

```
bootstrap [-v | -vv | --verbosity=N] build [--dest DIR] [--force]
          [--dry-run]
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
> domain, so no domain `Params` (it declares its own, `pin()` included).
> Its `INCLUDES` are ids of installed bootstraps (`py/kit`) or paths
> relative to it (`../common`); only a bootstrap by a path may name a path.
> Tests of the tool use it for fixtures; no code may treat it as
> `bootstraps/<name>` of a domain.

A bootstrap is tried with no install and no change of an installed package;
this is the place of `register`.

`bootstrap build <reference> --help` shows the params of that bootstrap:
the usage with the options of `build` and the params of the target, its
description, the required params marked, the optional ones in brackets
with the `cli_help` of each and, for a derived default, where it comes from
or why the param is required here (the value of a default is not shown), and
the number of files as `N files`. The data is that of
`plan.describe`, the same as `describe --output json` gives later.
`bootstrap build --help` without a reference shows the static part and the
line "params depend on the bootstrap: `bootstrap build <bootstrap> --help`".
A bootstrap that cannot be loaded prints the reason and exits with 1.

The commands are the slices; each is its own commit. The first is `build`;
after it `list`, `describe` and `export` (the shapes of the first two are in
the story table, `--output json` for both), in this order unless told otherwise.

Two phases of parsing:

1. the function and the id are read (`build ingots/entity`), the entry
   points are listed without importing them, only the domain of the id is
   loaded, then the bootstrap;
2. the params of that bootstrap are added to the parser, and the rest of
   the line is parsed.

`bootstrap build ingots/entity --help` shows the params of that one
bootstrap. A broken plugin breaks its own commands, and `list` prints it as
broken, with the reason.

### Build

```
resolve id -> load descriptor -> collect files (INCLUDES) -> check the
placeholders against the params -> read the values (options, git config,
defaults) -> check them -> render all files and paths -> check the paths ->
the plan -> (dry run: print) -> check the destination -> write -> print
the next steps
```

The first failure stops the run with its file and line.

**Exclude.** A descriptor may hold `EXCLUDE`, a list or tuple of `str`: the
files of the bootstrap that belong to the bootstrap and not to the result,
its own `README.md` above all. A pattern is an exact path or a glob (`*` is
a part of a name, `**` any number of directories, as `PurePath.full_match`),
anchored at the root of the bootstrap and matched against the path as the
bootstrap holds it (`README.md.tmpl`, `dot-x`, `@NAME@.py`, not the rendered
one); a pattern also takes a directory with all under it, so `docs` and
`docs/**` are the same. A file left out is not rendered, not scanned for
placeholders (a param it alone uses is not asked, a typo in it is no
error), not in `describe`'s `files` and not written. Only the files of the
bootstrap itself: an include has its own `EXCLUDE`, and one of the includer
does not reach it. `export` still copies everything, the descriptor with its
`EXCLUDE` too, so the copy is the same bootstrap. A value that is no list
or tuple of `str`, an empty pattern, an absolute one (`/`, `~`) or one with
a `..` is a `BrokenBootstrapError`. A pattern that matches no file is no
error of `build`; `testing` reports it (step 3).

**Next steps.** A descriptor may hold `NEXT_STEPS`, a string for what is
left to the author after the files are there (wire the unit into the
project, run a command). It is rendered like a template (`@NAME@`, `@@`)
with the params of the whole build, so a param that only the text uses is
asked, and an undeclared placeholder is `UnknownPlaceholderError` naming
`NEXT_STEPS of <id>`, before the first write. A value that is not a string
is a `BrokenBootstrapError`. The texts of a bootstrap and of its includes
(the includer first, then the includes in order, depth first; a diamond is
told once) are stripped, the empty ones dropped, and kept in
`Plan.next_steps`. After a write `build` prints them to stdout:

```
next steps:
  Wire order into the unit.

  Text of an include.
```

the texts indented by two spaces and a blank line between one and the next;
nothing for a bootstrap with none, and nothing under `--dry-run` (the files
are not there yet). Nothing is written into the project: the text is for
the person or the agent that ran the build.

### List

`bootstrap list [--output FORMAT]` shows what is installed. It is the one command
that imports every domain and every bootstrap of it: that is how a
directory is known to be a bootstrap (its `DESCRIPTION`), so it reports
what fails instead of failing itself.

```
resolve the domains (entry points) -> import each domain package ->
a candidate is a subdirectory with an `__init__.py` whose name matches
`^[a-z]\w*$` -> load it as `build` does, and compose its params and its
files (the conflicts that `build` would find) -> one line per bootstrap
```

- A candidate that is no bootstrap (no `__init__.py`, a name that is
  private or not lower case, no `DESCRIPTION`) is skipped without a word:
  a domain may hold helper packages.
- A candidate that is broken (it raises on import, has no `Params`, a
  reserved param name, a `DESCRIPTION` that is not a string) is listed with
  the reason; so is a domain that cannot be imported, is claimed by two
  packages or is not a directory on the file system (see below), under its
  bare name (`ingots`, not `ingots/x`), since no bootstrap of it is known.
- A plugin is foreign code, and what it does while it is imported breaks
  only itself: any `Exception` and a `SystemExit` (a `sys.exit()` at import
  time) make it broken, with `SystemExit: 3` as the reason, for `list` and
  for `build` alike; a `KeyboardInterrupt` is not caught. The exits of this
  tool (argparse's) are raised outside of any import and are not touched.
- A bootstrap is read by path, so a domain package must be a real
  directory. A package inside an archive (a zip, a `.pyz`, a wheel put
  straight on `sys.path`) is a `BrokenBootstrapError` for `load` and a
  broken domain for `list`, with a reason that says so; nothing in the
  tool reads files from an archive.
- The reason names its place: `no Params class in ingots.old`,
  `cannot import ingots.old: RuntimeError: boom` (a domain that fails to
  import the same way: `cannot import ingots: ...`; a path bootstrap names
  the absolute path of its `__init__.py`); every reason of a broken
  bootstrap names its place, also `reserved names of params: dest in
  ingots.old` and `DESCRIPTION must be a str, not int in ingots.old`; the
  text of a `SystemExit` is `SystemExit: 3` or `SystemExit: msg`, and plain
  `SystemExit` for `sys.exit()`; a domain that is not a directory reads
  `the domain package is not a directory: <archive>/<package>`; a package with
  no path at all (`__path__ = []`) is the same, with the package name for the
  path; a directory that cannot be read is `cannot read <directory>:
  <strerror>` (`Permission denied`, no path repeated), one entry under the
  bare domain name, and `load` of it is a broken bootstrap too; it is the `reason` of the
  `BrokenBootstrapError` that `load` raises, from the original error
  (`raise ... from error`), so the traceback is kept.
- A candidate that raises on import is broken, even if it would have had no
  `DESCRIPTION`: what it declares cannot be known. A domain is named by its
  entry point name, also when it fails whole. With `-v`, one INFO line per
  domain, whether it imports or not.
- The list is sorted by the id as a string (`py-x/a` before `py/a`). The exit code is 0 whatever is broken: a
  broken plugin is data of `list`, not its failure. An empty list is
  nothing in the text form and `[]` in JSON; no other output.
- `--output` is `text` (the default) or `json`; another value is a usage
  error. The format is a choice of one option, not a flag per format: a
  third one (`pretty`, a table) is a new value, and `describe` takes the
  same option.
- Text, one line per entry, the ids padded to the longest:
  `ingots/entity  An entity of the ingots.`; a broken one:
  `ingots/old  BROKEN: no Params class in ingots.old`. A description of
  more than one line is cut to its first line in this form (one line per
  entry is the contract of it): the description is stripped first, then its
  first line is taken and stripped again, so `"\nsecond"` is `second` and
  `"Title   \nmore"` is `Title`; an empty one gives the
  bare id with no trailing spaces. A reason of more than one line is cut the
  same way after `BROKEN: ` in this form; JSON keeps it whole.
- `--output json` is a list of `{"id", "description", "reason"}`, `reason` is
  `null` for a good one and `description` is `""` for a broken one;
  `json.dumps(..., indent=2, ensure_ascii=False)`, a description is whole,
  as written.

`py_bootstrap.list_bootstraps()` gives the same entries as `Listed`.

### Agent

`describe --output json` and the Python API give the same data:

```json
{"id": "ingots/entity", "description": "...",
 "required": [{"name": "author", "pattern": "", "cli_help": "who writes",
               "reason": "git config user.name is not set"}],
 "optional": [{"name": "description", "pattern": "", "cli_help": "one line",
               "default": "", "default_from": null}],
 "files": ["@PYTHON_NAME@.py"],
 "next_steps": ["Wire @NAME@ into the unit."]}
```

Every entry of `required` and `optional` ends with `"deprecated"`: `null`,
or the reason of a deprecated `Param`. In the text form the line of the
param ends with `(deprecated: <reason>)`, after its other note.

`next_steps` is the text of `NEXT_STEPS` of the bootstrap and of each
include that has one, as written (stripped, the placeholders in it), `[]`
for none.

`default` is the string of a plain default and `null` for one derived by a
function: its value is not shown, `default_from` says where it comes from
(`"git config user.name"`, `"the installed version of ingots"`, or
`"derived"` for a function that does not say) and is `null` for a plain
default. `reason` of a required param is why it has no value on this machine
(`git config user.name is not set`), `null` for a param with no default at
all. The params and the files are those of `plan.describe`, in its order,
and that runs the functions to tell `required` from `optional` (the same as
`build --help`), so the output is true for this machine: `author` is
required where there is no git config. The error of a build that lacks such
a param names the reason too: `required and not given: author (git config
user.name is not set)`.

Text form (`--output text`, the default): the id, the description as written
but stripped at its end (an empty one gives no line), then the sections
`required:`, `optional:` and `files:` that are not empty, each after a blank
line (and `next steps:` after `files:`, the texts as `build` prints them).
A param is `  --kebab-name  <text>`, the names padded to the longest of
its section; the text is the `cli_help`, ` (pattern: <pattern>)` if it has one
and one note: in `required:` with a reason ` (required: <reason>)`, in
`optional:` ` (default: <repr>)` for a plain default (`''`, `'x'`,
`"it's"`: one line whatever the value) or ` (default: <default_from>)` for a
derived one, as it is; the parts that are not empty joined by one space; with no text at all it is the bare name, no trailing spaces. A file
is its path indented by two spaces, as a param is. JSON
keeps the description whole and its keys in the order of the example.

A default that does not match its own `pattern` is a mistake of the
bootstrap; `describe` reports it as it is (the probe is silent and checks no
pattern) and `build` fails on it. Finding it is the job of
`py_bootstrap.testing` (slice 7), not of `describe`.

A bootstrap that cannot be loaded, or a
placeholder that is not declared, is an error with exit code 1, as in `build`.

The agent calls `describe`, then `build`, and writes the meaningful part
alone, instead of generating the skeleton token by token.

### Export

```
bootstrap export [--dest DIR] [--force] [--dry-run] <bootstrap>
```

`export` copies a bootstrap as it is, to change it: the copy is itself a
bootstrap, so `bootstrap build ./kit` works on it at once. It is the place
where one begins to write a bootstrap of one's own (`py/kit` is copied,
then changed).

- **What is copied.** The directory: every file as it is, templates not
  rendered, the names (`dot-`, `@NAME@`) as written, the root `__init__.py`
  (the descriptor) included, the executable bit kept (the same two modes as
  `build`). `collect_files` is the one walker, with `with_descriptor=True`.
- **What is left out.** `__pycache__` and the system files of an OS (a
  load never writes a `__pycache__` beside a bootstrap: `discovery` turns
  `sys.dont_write_bytecode` on while it imports a descriptor, for every
  command, and restores it):
  `is_system_name` is a casefolded name in `SYSTEM_NAMES` (`.DS_Store`,
  `Thumbs.db`, `desktop.ini`, `$RECYCLE.BIN`, `__MACOSX`, ...), or a name
  beginning with `._` or `.trash-` (casefolded as well: `.Trash-1000`).
  The rule is the same for `build`
  and `describe`: such a file is never part of a bootstrap. `.git`,
  `.idea` and the like are not system names.
- **Where.** `--dest` is `./<name>`, `name` being the part of the id after
  the last `/` (the directory name of a path). It is not `.`: that would
  spill `__init__.py` and the templates over the current folder. (The
  default is one line to change.)
- **Conflicts.** The rule of `build` without `--skip-existing`: an existing
  file is `ConflictError` with every path and nothing is written; `--force`
  overwrites. A half copied bootstrap is useless, so there is no skip. The
  plan is the files with their bytes, `apply_plan` writes it.
- **`--dry-run`** prints what would be written and writes nothing.
- **Output.** One absolute path per line, sorted by the `as_posix()` text
  (as the dry run of `build`), the files written (or that would be); exit
  code 0. Errors as for `build`: exit 1, to stderr; a file where `--dest`
  or a subdirectory must be, and a symlink to a directory, are the plain
  `BootstrapError` with the path, as there.
- **Not into itself.** A `--dest` that is the directory of the bootstrap or
  lies inside it is a `BootstrapError` before anything is written
  (`cd kit && bootstrap export ./` would make `kit/kit`).
- **Python.** `export(reference, dest=None, *, force=False, dry_run=False)
  -> tuple[Path, ...]` and `export_bootstrap(bootstrap, ...)`, the same
  pair as `describe`.
- **Itself only.** The export is explicit and copies the bootstrap alone:
  with `INCLUDES` the copy holds the own files and the own `__init__.py`
  with the same `INCLUDES` (it is not flattened), and the params of its
  domain are not copied. A copy has no domain (it is a path), so what it
  lost is for the consumer of the copy to decide, when it needs it; the
  tool adds nothing and flattens nothing (it still loads the includes, so
  one that cannot be found is an `IncludeError`).

### Testing

`py_bootstrap.testing` is for the author of a domain: the contract of the
framework, checked on every bootstrap, in three lines.

```python
class TestIngots(BootstrapContractMixin, unittest.TestCase):
    DOMAIN = "ingots"
    PARAMS = {"ingots/entity": {"name": "order"}}
```

- `BootstrapContractMixin` is a mixin, not a `TestCase` (so that `unittest` never
  collects it on its own); it has one test, which
  runs a `subTest` per bootstrap of `DOMAIN` that `list_bootstraps` shows,
  so one failure does not hide the others. A bootstrap shown broken, and a
  domain that failed whole, is a failure with the reason; an empty domain,
  or one that is not installed, is a failure that names it. A bootstrap that
  `__all__` hides is not tested on its own: the ones that include it
  cover its files.
- `PARAMS` gives the values of the required params by id; the optional
  ones keep their defaults. A bootstrap with no required param needs no
  entry. A required param with no value is a failure that names it. A key
  of `PARAMS` that is no bootstrap the domain offers (one that `__all__`
  hides included) is a failure too: it is almost always a typo, and its
  values would never be used. A class that
  mixes the mixin in and sets no `DOMAIN` fails with a message that says
  so.
- The contract of one bootstrap, `check(reference, params=None)` (and
  `check_bootstrap(bootstrap, params=None)` for one already loaded, as
  `describe` has `describe_bootstrap`), gives one line per problem and an
  empty tuple for a good one; it needs no `unittest`, so a script or an
  agent can call it:
  1. it loads (`BrokenBootstrapError` and `IncludeError` are problems; only
     `check` has this step);
  2. `diagnose` is empty: no placeholder that is not declared, no param of
     its own class that no file uses; and the same for each include,
     recursively, whether or not `__all__` offers it: an include may use a
     param that only its includer declares (a base that the includer
     completes), so its placeholders are checked against the composed class
     of the bootstrap checked, which is the class `build` renders every file
     with, and its own params against its own class;
  3. the default of every `Param` matches its own `pattern` (what `describe`
     shows as it is and `build` refuses); a default function is run with
     the values of `params`; one that cannot be derived because a value is
     missing is left to step 5, which reports it, and one that raises
     anything else is a problem;
  4. every pattern of `EXCLUDE` matches a file of its own bootstrap, the
     same for each include (a typo would leave the file in the result);
  5. a `build` into an empty temporary directory succeeds with `params`, and
     nothing is left behind.

  Every line begins with the id of the bootstrap it is about (an include
  has its own id there), also a fault of reading its files; one fault is
  one line, however many steps meet it (a conflict of bases, a template
  that is not UTF-8); a fault that is not a `BootstrapError`, such as a
  `@computed` that raises a `ValueError`, is a line too:
  `<id>: <Type>: <message>`. A `@computed` or a default that returns what is
  not a `str` is a `BootstrapError` naming it, so a line like any other.

  `check` of a path that is a file, not a directory, is one line, the
  error of the load.
- `built(reference, params=None)` is a context manager that builds into a
  temporary directory, gives its `Path` and removes it on exit: the author
  writes the checks of the content (names, the files of the result) on
  top of it. The contract checks nothing of the content.
- Only the standard library; nothing is written outside the temporary
  directory.

The same contract on the command line, for the author at his desk and for
an agent:

```
bootstrap test <bootstrap> [<params>]
```

`<bootstrap>` is an id or a path, as for `build` (`bootstrap test ./` is
the bootstrap in the current directory), and the params are options of the
target, as in `build` (`bootstrap test ./ --name order`; `--help` after the
reference shows them, a missing required one is a usage error). `test` is
the one command that must work on a faulty bootstrap, and `describe`, which
gives `build` its options, fails on a placeholder that is not declared; so
when it fails, `test` takes the declared params of the composed class as
options, all of them optional: the typo is then a line of the report, with
the other problems (exit code 1, no usage error). A required value that is
missing is not reported in that mode: the plan names the placeholder that is
not declared before the missing params (the order of the errors of the
core), so it shows when the typo is fixed. There is no `--dest`: the build
goes to a temporary directory. A problem is
a line on stdout and the exit code is 1; a good bootstrap prints
`<id>: ok` and exits with 0. A bootstrap that cannot be loaded is no line of
its own: it is the usual error of `main` with exit code 1, as in `build`.
It checks one bootstrap; the whole domain is `BootstrapContractMixin`.

## API sketch

```python
class Param:                       # a descriptor: an option
    default: str | Callable[[Params], str] | None   # None: required
    pattern: str
    cli_help: str
    deprecated: str | None         # the reason; None: not deprecated

class computed:                    # a descriptor: a derived value
    deprecated: str | None
    def __new__(cls, func=None, *, deprecated=None): ...  # deprecated= alone: the decorator

class Params:                      # the base of every Params class
    def __init__(self, given: Mapping[str, str] = ...): ...
    @classmethod
    def declared(cls) -> dict[str, Param | computed]
    @classmethod
    def options(cls) -> dict[str, Param]

def describe(bootstrap) -> Described         # required, optional
def diagnose(bootstrap) -> Diagnosis         # unknown, unused_own
def make_plan(bootstrap, dest, given) -> Plan  # nothing is written
def apply_plan(plan, on_conflict=OnConflict.ERROR) -> None
```

The shapes are in `prototype/proto.py` and run. The classes of the model
(`Bootstrap`, `SourceFile`, `Plan`, `PlannedFile`, `Described`,
`Diagnosis`) are frozen data and have no logic; the logic is in module
functions. `Params` is the one class with behaviour: it is the lazy values.
(The prototype keeps `Plan.apply` for brevity; the package does not.)

Public, in `py_bootstrap`:

```python
py_bootstrap.build("ingots/entity", dest, name="order", dry_run=False)
py_bootstrap.describe("ingots/entity") -> dict
py_bootstrap.export("ingots/entity", dest=None, force=False, dry_run=False) -> tuple[Path, ...]
py_bootstrap.list_bootstraps() -> tuple[Listed, ...]   # id, description, reason
py_bootstrap.testing.BootstrapContractMixin   # the contract of each bootstrap of a domain
py_bootstrap.testing.check(reference, params=None) -> tuple[str, ...]
py_bootstrap.testing.check_bootstrap(bootstrap, params=None) -> tuple[str, ...]
py_bootstrap.testing.built(reference, params=None)   # context manager: Path
```

`py_bootstrap.testing` checks every bootstrap of a domain against the
contract ("Testing"): the test of a domain is three lines.

## Threats

| Threat | Answer |
| --- | --- |
| A value leads a path out of the destination (`--name ../../x`) | the `name` pattern; a rendered path outside the destination is an error (checked) |
| A template overwrites the files of the user | an existing file is an error unless `--force` (checked) |
| A plugin runs code while the parser is built | a plugin is imported only when it is the target, or by `list`, which imports all and reports what fails; the parser never imports one |
| A plugin on the path clashes with a built-in id | the domain name is the entry point name, unique by its package; a clash of two packages is an error naming both |
| A template renders a secret from the environment | templates see only the declared params; none reads the environment but `git config` for `author` |
| The `@` of a `.tmpl` of a user is read as a placeholder | strict error with the place, `@@` to escape |

## Pre-mortem

- **The params derived from templates are too clever.** An author adds a
  placeholder and gets a new required option without a thought. Mitigation:
  `describe` and `diagnose` are in the test of the bootstrap, and a new
  required option is seen in the test diff.
- **The own class of a descriptor is skipped.** `diagnose` then takes the
  attributes of a shared mixin as the bootstrap's own and reports them
  unused. The convention is in the rules, and the test of a domain fails
  loudly.
- **Two linearisations of bases do not agree.** A diamond of mixins is
  fine; a real conflict is a `TypeError` of the combined class, which the
  loader reports as `BrokenBootstrapError` with the ids.
- **`@NAME@` in a file that is not meant to be rendered.** It is rendered only
  in `*.tmpl`; the rest is bytes.
- **A domain of a plugin is slow to load.** `build` imports only the target's
  domain; `list` imports every domain, so a slow one slows `list` alone.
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

0. **Params are a class** (the proposal of the user): `Param` (an option),
   `@computed` (derived, not an option), mixins by theme, composition by
   inheritance with the loader combining includes and the domain, and
   `diagnose`. The first variant (a dict by name) is kept in
   `v1-dict-params/`.

1. The user of a package never switches a bootstrap off: only the list of
   the domain (`__all__`, `_`).
2. A directory is built as `build ./dir` (a path as the reference, no
   `--src`, no `build-local`, no search order): in 1.0.
3. The descriptor is Python (`__init__.py`), no dependency for a file format.
4. An id is always `domain/name`. The name is the package name with its
   inner underscores shown as hyphens (`op_policy` is `ingots/op-policy`),
   the one form that every output uses; both spellings are read, in a
   target, in `INCLUDES`, in `__all__` and in `PARAMS`. No map: the
   directories keep their underscores (a hyphen cannot be imported).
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

1. **Core and `build`** (no `INCLUDES`, no domain `Params`, no `__all__`,
   no `pin()`: they are slice 5; the package ships no bootstraps of its
   own, so the tests use fixture directories): `Param`, `computed`, `Params`, `render`, `describe`, `plan`,
   the discovery of domains, the two-phase CLI with `-v`/`--verbosity` and
   `--dest --force --dry-run`; `register`, `ENABLED_TEMPLATES`, the old
   core and the built-in bootstraps of 0.x are removed (presets are
   separate packages, not part of the core).
2. **`list`** (`--output json`): `discovery.list_bootstraps`, `cli` command `list`.
3. **`describe`** (`--output json`).
4. **`export`**: a bootstrap copied as it is, to change it (see "Export").
5. **Composition**: `INCLUDES`, the domain `Params` class, `pin()`, `__all__`.
6. **Built-ins on the kit template**: parked by the user (2026-12-22): the
   package stays a tool and ships no bootstraps; presets are packages of
   their own. May come back.
7. **For agents**: `py_bootstrap.testing` and the command `test`
   ("Testing"), then the docs, a
   skill in `claude-kit` ("generate skeletons through `bootstrap`").
8. **Release 1.0.0**; then `claude-kit` as a domain, and the domain
   `ingots` in `ingots-libs` (`addon`, `entity`, `operation`, ...) by the
   layout of `ingot-mail`.
