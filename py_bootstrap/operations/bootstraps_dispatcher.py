__all__ = ("BaseBootstrapsDispatcherOperation",)

import logging
import typing as t

from py_bootstrap.base import BaseCliOperation
from py_bootstrap.cache import BootstrapsCache

if t.TYPE_CHECKING:
    from argparse import ArgumentParser

    from py_bootstrap.cache import BootstrapDescriptor


logger = logging.getLogger(__name__)


class BaseBootstrapsDispatcherOperation(BaseCliOperation):

    @classmethod
    def prepare_cli_parser(cls, parser: "ArgumentParser"):
        cache = BootstrapsCache.get_instance()
        domains_subparsers = parser.add_subparsers(
            title="Found domains", dest="domain_name", required=True
        )
        for domain_descriptor in cache.get_domain_descriptors():
            domain_subparser = domains_subparsers.add_parser(
                name=domain_descriptor.name,
                description=domain_descriptor.description,
                help=domain_descriptor.description,
            )
            bootstraps_subparsers = domain_subparser.add_subparsers(
                title="Found bootstraps", dest="bootstrap_name", required=True
            )
            for descriptor in cache.get_descriptors(domain=domain_descriptor.name):
                cli_description = cls.get_cli_bootstrap_subparser_description(
                    descriptor=descriptor
                )
                bootstrap_subparser = bootstraps_subparsers.add_parser(
                    name=descriptor.name,
                    description=descriptor.description,
                    help=cli_description,
                )
                cls.prepare_cli_bootstrap_subparser(
                    parser=bootstrap_subparser, descriptor=descriptor
                )

    @classmethod
    def get_cli_bootstrap_subparser_description(
        cls, descriptor: "BootstrapDescriptor"
    ) -> str:
        raise NotImplementedError(
            f"{cls.__name__}.get_cli_bootstrap_subparser_description"
        )

    @classmethod
    def get_cli_bootstrap_subparser_help(
        cls, descriptor: "BootstrapDescriptor"
    ) -> str:
        raise NotImplementedError(f"{cls.__name__}.get_cli_subparser_help")

    @classmethod
    def prepare_cli_bootstrap_subparser(
        cls, parser: "ArgumentParser", descriptor: "BootstrapDescriptor"
    ):
        raise NotImplementedError(
            f"{cls.__name__}.prepare_cli_bootstrap_subparser"
        )

    def run(self):
        operation = self.build_operation()
        operation.set_cli_namespace(namespace=self.cli_namespace)
        operation.run()

    def build_operation(self) -> "BaseCliOperation":
        raise NotImplementedError(f"{self.__class__.__name__}.build_operation")

    def get_descriptor(self) -> "BootstrapDescriptor":
        cache = BootstrapsCache.get_instance()
        descriptor = cache.get_descriptor(
            domain=self.cli_namespace.domain_name,
            name=self.cli_namespace.bootstrap_name,
        )
        return descriptor
