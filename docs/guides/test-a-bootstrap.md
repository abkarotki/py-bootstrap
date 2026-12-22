# Test a bootstrap

## One bootstrap, from the command line

```console
$ bootstrap test ./hello --name demo-app
hello: ok
```

A good bootstrap prints `<id>: ok` and exits with 0. Otherwise `test` prints a
line per problem on stdout, each beginning with the id of the bootstrap it is
about, and exits with 1. A bootstrap that is broken is not an error of `test`:
it is the thing it reports.

The contract that is checked:

- the descriptor is valid and the includes load;
- every placeholder of a file or a path is declared in the composed `Params`,
  and every param of the bootstrap's own class is used by some file (an
  include is diagnosed on its own, against the composed class of the
  bootstrap checked);
- every default matches its pattern (a default function is run);
- a build into a temporary directory succeeds, so a `@computed` that raises or
  returns a non-string is caught here.

The params that the bootstrap requires are given as for `build`
(`--name demo-app`). If the target cannot even be described, `test` takes the
declared params as optional and reports what it can.

## A whole domain, from your tests

For the author of a package of bootstraps, `py_bootstrap.testing` (not
re-exported from `py_bootstrap`):

```python
import unittest

from py_bootstrap.testing import BootstrapContractMixin


class TestMyDomain(BootstrapContractMixin, unittest.TestCase):
    DOMAIN = "mydomain"
    PARAMS = {"mydomain/library": {"name": "demo"}}   # the required params, by id
```

The mixin (it is not a `TestCase`, so it is collected only as part of yours)
runs one `subTest` per bootstrap of the domain, hidden ones through the
bootstraps that include them. A bootstrap that `list` shows as broken is a
failure with its reason, so is a key of `PARAMS` that no bootstrap of the
domain has, and so is an empty domain or one that is not installed (almost
always a wrong `DOMAIN`).

The pieces are public too:

`check(reference, params)` / `check_bootstrap(bootstrap, params)`
: The same contract, as a list of lines (empty is good).

`built(reference, params)`
: A context manager: builds into a temporary directory and gives its path,
  for tests of the result (does the generated project pass its own tests?).
