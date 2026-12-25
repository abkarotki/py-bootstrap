# Use it from an agent

A program, or an AI agent, that needs a project skeleton should not write the
files itself: it asks `bootstrap` for them. The steps below are the same for a
person; what makes them safe for a program is that every one prints data
(`--output json`) and tells its result by an exit code.

## 1. Find the bootstrap

```console
$ bootstrap list --output json
```

A list of `{"id", "description", "reason"}`; `reason` is `null` for a bootstrap
that works. One with a `reason` is broken: do not use it. Exit code is 0
whatever is broken.

## 2. Ask what it needs

```console
$ bootstrap describe --output json examples/hello
```

```json
{
  "id": "examples/hello",
  "description": "A cheat sheet of the bootstrap commands, a page per command",
  "required": [
    {"name": "name", "pattern": "[a-z][a-z0-9]*([-_][a-z0-9]+)*", "cli_help": "kebab or snake case", "reason": null, "deprecated": null}
  ],
  "optional": [],
  "files": ["README.md", "commands/build.md", "..."],
  "next_steps": []
}
```

`required` must all be given; each has a `pattern` that the whole value must
match; `reason` says why a param is required here when its default could not
be derived (`"git config user.name is not set"`), else it is `null`.
`optional` carry a `default` (`null` when it is derived by a function) and
`default_from`, where a derived default comes from (`"git config
user.name"`, or `"derived"`; `null` for a plain default). `deprecated` is
the last key of each entry: `null`, or the reason the author gave for a value
kept for the includers (`"use @NEW@"`); it still works, prefer what the reason
names. `files` are the paths as the bootstrap holds them, with the
placeholders in them (`@PYTHON_NAME@/mod.py`); the rendered paths come from
the next step. `next_steps` are the texts the author is told after a build
(`NEXT_STEPS` of the bootstrap and of its includes), as written.

## 3. Look before you write

```console
$ bootstrap build --dry-run --dest=demo examples/hello --name demo
```

Prints the paths as they would be written (`demo_app/mod.py`) and writes
nothing. A build checks and renders everything
before it writes the first file, so a bad param or a clash with an existing
file is found here, not half way.

## 4. Build

```console
$ bootstrap build --dest=demo examples/hello --name demo
```

If a file of the build names a deprecated value, `build` logs a
`WARNING: @OLD@ is deprecated: <reason>` on stderr for each (not on stdout);
it never fails on it. After the files are written `build` prints the `next steps:` of the
bootstrap, if it has any: what is left for you to do, read it. An existing
file is an error; add `--force` to overwrite or `--skip-existing` to keep
it. Params are options after the bootstrap, so
`bootstrap build examples/hello --help` shows them for that bootstrap.

## Read the result by the exit code

| Code | Meaning | Where to look |
|------|---------|---------------|
| 0 | done | |
| 1 | an error of the bootstrap or of the build (unknown id, a value that does not match its pattern, a file in the way) | one message on stderr |
| 2 | a usage error (a required param missing, an unknown option) | usage and message on stderr |

An error names the bootstrap and the param or file, so it can be shown or fixed
as it is. Do not retry with the same arguments: a code 1 or 2 does not go away.

## When there is no such bootstrap

Do not improvise the skeleton from memory. Say that no bootstrap fits and ask
what to do: {doc}`write one <write-a-bootstrap>` (`bootstrap export` copies an
existing one to start from) or take another. After changing a bootstrap run
`bootstrap test <bootstrap>`: it prints `<id>: ok`, or a line per problem.
