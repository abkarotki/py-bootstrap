# `describe`

Show the params and the files of a bootstrap.

    bootstrap describe [--output text|json] <bootstrap>

    bootstrap describe examples/hello
    bootstrap describe --output json examples/hello

The required params, the optional ones with their defaults and patterns, and
the files that a build would write. `--output json` is for a program.

Try next: describe a bootstrap before you build it, to know what it asks for.
