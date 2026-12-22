# `test`

Check a bootstrap against the contract of the framework.

    bootstrap test <bootstrap> [<params>]

    bootstrap test examples/hello --name demo

No placeholder that is not declared, no param that no file uses, every default
matching its pattern, and a build into a temporary directory that succeeds.
A good bootstrap prints `<id>: ok`; a problem is a line on stdout and the exit
code 1.

Try next: for a whole domain of bootstraps, mix
`py_bootstrap.testing.BootstrapContractMixin` into a `unittest.TestCase`.
