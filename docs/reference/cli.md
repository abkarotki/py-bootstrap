# CLI reference

Generated from the `bootstrap` argument parser. The params of a bootstrap
are not listed here: they depend on the bootstrap, and `bootstrap build
<bootstrap> --help` shows them.

**Exit codes.** 0 on success; 1 on an error of a bootstrap or of the build
(the message is on stderr), and for `test` when it finds a problem (the
lines are on stdout); 2 on a usage error (argparse). `list` exits with 0
whatever is broken.

```{eval-rst}
.. argparse::
   :module: py_bootstrap.cli
   :func: build_parser
   :prog: bootstrap
```
