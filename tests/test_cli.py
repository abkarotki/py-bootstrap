import typing as t

from py_bootstrap.cache import BootstrapsCache
from py_bootstrap.testing import BaseBootstrapTestCase

if t.TYPE_CHECKING:
    ...

CACHE = BootstrapsCache.get_instance()


class CliTestCase(BaseBootstrapTestCase):

    def test_help(self):
        output = self.call_cli("--help")
        assert "usage: bootstrap [-h]" in output
        assert "Bootstrap your's Python projects, and more!" in output
        assert "-h, --help" in output
        assert "-v, --verbose" in output
        assert "--dry-run" in output
        assert "  list " in output
        assert "  build " in output
        assert "  export " in output
        assert "  register " in output

    def test_no_help(self):
        output = self.call_failing_cli()
        assert "error" in output

    def test_list_help(self):
        output = self.call_cli("list", "--help")
        assert "usage: bootstrap list [-h]" in output
        assert "Prints brief info for every found bootstrap" in output

    def test_build_help(self):
        output = self.call_cli("build", "--help")
        assert "usage: bootstrap build [-h]" in output
        assert "Generates a skeleton of something from a given bootstrap." in output
        assert "-h, --help" in output
        assert "Found domains:" in output
        assert "  dev " in output
        assert "Provides development bootstraps" in output
        assert "  py " in output
        assert "Provides bootstraps for pure Python projects" in output

    def test_build_dev_help(self):
        output = self.call_cli("build", "dev", "--help")
        assert "" in output
        assert "-h, --help" in output
        assert "Found bootstraps:" in output

    def test_build_py_help(self):
        output = self.call_cli("build", "py", "--help")
        assert "" in output
        assert "-h, --help" in output
        assert "Found bootstraps:" in output


class BootstrapsDispatcherCliTestCaseMixin:
    """Shared checks for the two domain/bootstrap dispatchers.

    A mixin rather than a ``TestCase`` so that ``unittest`` runs these checks
    only through the ``build`` and ``export`` subclasses below.
    """

    operation_name: str
    cli_description: str

    def test_help(self):
        output = self.call_cli(self.operation_name, "--help")
        """
        usage: bootstrap build [-h] {dev,py} ...

        Generates a skeleton of something from a given bootstrap.

        options:
          -h, --help  show this help message and exit

        Found domains:
          {dev,py}
        """
        assert f"usage: bootstrap {self.operation_name} [-h]" in output
        assert self.cli_description in output
        assert "Found domains:" in output

    def test_help_lists_every_found_domain(self):
        output = self.call_cli(self.operation_name, "--help")

        domains = list(CACHE.get_domain_names())
        assert domains, "no bootstrap domains were discovered"
        for domain in domains:
            with self.subTest(domain=domain):
                assert domain in output

    def test_missed_domain(self):
        output = self.call_failing_cli(self.operation_name)

        assert "the following arguments are required" in output
        assert "domain_name" in output

    def test_unknown_domain(self):
        output = self.call_failing_cli(self.operation_name, "unknown")

        assert "argument domain_name: invalid choice: 'unknown'" in output

    def test_domain_help(self):
        for domain in CACHE.get_domain_names():
            with self.subTest(domain=domain):
                output = self.call_cli(self.operation_name, domain, "--help")
                """
                usage: bootstrap build dev [-h] {bootstrap} ...

                Bootstraps for dev

                options:
                  -h, --help  show this help message and exit

                Found bootstraps:
                  {bootstrap}
                """

                assert (
                    f"usage: bootstrap {self.operation_name} {domain} [-h]"
                    in output
                )
                assert f"Bootstraps for {domain}" in output
                assert "Found bootstraps:" in output

    def test_domain_help_lists_every_found_bootstrap(self):
        for domain in CACHE.get_domain_names():
            output = self.call_cli(self.operation_name, domain, "--help")
            for descriptor in CACHE.get_descriptors(domain=domain):
                with self.subTest(domain=domain, bootstrap=descriptor.name):
                    assert descriptor.name in output

    def test_missed_bootstrap(self):
        for domain in CACHE.get_domain_names():
            with self.subTest(domain=domain):
                output = self.call_failing_cli(self.operation_name, domain)

                assert "the following arguments are required" in output
                assert "bootstrap_name" in output

    def test_unknown_bootstrap(self):
        for domain in CACHE.get_domain_names():
            with self.subTest(domain=domain):
                output = self.call_failing_cli(
                    self.operation_name, domain, "unknown"
                )

                assert (
                    "argument bootstrap_name: invalid choice: 'unknown'"
                    in output
                )

    def test_bootstrap_help(self):
        for domain in CACHE.get_domain_names():
            for descriptor in CACHE.get_descriptors(domain=domain):
                with self.subTest(domain=domain, bootstrap=descriptor.name):
                    output = self.call_cli(
                        self.operation_name, domain, descriptor.name, "--help"
                    )

                    assert (
                        f"usage: bootstrap {self.operation_name} {domain}"
                        f" {descriptor.name} [-h]" in output
                    )


class BuildBootstrapsCliTestCase(
    BootstrapsDispatcherCliTestCaseMixin, BaseBootstrapTestCase
):
    """Covers ``BuildBootstrapsDispatcherOperation``'s parser."""

    operation_name = "build"
    cli_description = "Generates a skeleton of something from a given"


class ExportBootstrapsCliTestCase(
    BootstrapsDispatcherCliTestCaseMixin, BaseBootstrapTestCase
):
    """Covers ``ExportBootstrapsDispatcherOperation``'s parser."""

    operation_name = "export"
    cli_description = "Exports skeleton's data from a given bootstrap."


class RegisterBootstrapCliTestCase(BaseBootstrapTestCase):
    """Covers the ``register`` operation's parser and its validators."""

    def test_help(self):
        output = self.call_cli("register", "--help")
        """
        usage: bootstrap register [-h] --domain BOOTSTRAP_DOMAIN
                                  --name BOOTSTRAP_NAME --source SOURCE_PATH
                                  [-y]

        Registers a new bootstrap.

        options:
          -h, --help            show this help message and exit
          --domain BOOTSTRAP_DOMAIN
                                Specifies domain for registering a bootstrap.
          --name BOOTSTRAP_NAME
                                Specifies name of registered bootstrap.
          --source SOURCE_PATH  Specifies a directory with bootstrap files.
                                Current directory by default.
          -y, --yes-upload      Do not prompt for confirmation.
        """
        assert "usage: bootstrap register [-h]" in output
        assert "Registers a new bootstrap." in output
        assert "--domain BOOTSTRAP_DOMAIN" in output
        assert "--name BOOTSTRAP_NAME" in output
        assert "--source SOURCE_PATH" in output
        assert "-y, --yes-upload" in output

    def test_missed_required_arguments(self):
        output = self.call_failing_cli("register")

        assert "the following arguments are required" in output
        assert "--domain" in output
        assert "--name" in output
        assert "--source" in output

    def test_unknown_domain(self):
        output = self.call_failing_cli(
            "register",
            "--domain=unknown",
            "--name=tst-bootstrap",
            "--source=tests/tst-register-bootstrap-source",
        )

        assert "argument --domain: unknown domain does not exist" in output

    def test_known_domains_are_accepted(self):
        for domain in CACHE.get_domain_names():
            with self.subTest(domain=domain):
                output = self.call_failing_cli(
                    "register",
                    f"--domain={domain}",
                    "--name=tst-bootstrap",
                    "--source=tst-missed-source-dir",
                )

                assert "--domain" not in output.splitlines()[-1]

    def test_missed_source_path(self):
        domain = next(iter(CACHE.get_domain_names()))
        output = self.call_failing_cli(
            "register",
            f"--domain={domain}",
            "--name=tst-bootstrap",
            "--source=tst-missed-source-dir",
        )

        assert "argument --source" in output
        assert "directory does not exist" in output

    def test_source_path_is_not_a_directory(self):
        domain = next(iter(CACHE.get_domain_names()))
        output = self.call_failing_cli(
            "register",
            f"--domain={domain}",
            "--name=tst-bootstrap",
            "--source=pyproject.toml",
        )

        assert "argument --source" in output
        assert "is not a directory" in output
