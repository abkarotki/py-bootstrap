__all__ = ("BuildBootstrapsDispatcherOperation",)

import logging
import typing as t

from py_bootstrap.base import BaseCliOperation

from .bootstraps_dispatcher import BaseBootstrapsDispatcherOperation

if t.TYPE_CHECKING:
    from argparse import ArgumentParser

    from py_bootstrap.cache import BootstrapDescriptor


logger = logging.getLogger(__name__)


class BuildBootstrapsDispatcherOperation(BaseBootstrapsDispatcherOperation):
    cli_description = (
        "Generates a skeleton of something from a given bootstrap."
    )

    @classmethod
    def get_cli_bootstrap_subparser_description(
        cls, descriptor: "BootstrapDescriptor"
    ) -> str:
        return descriptor.op_build_cls.cli_description

    @classmethod
    def get_cli_bootstrap_subparser_help(
        cls, descriptor: "BootstrapDescriptor"
    ) -> str:
        return descriptor.op_build_cls.cli_help

    @classmethod
    def prepare_cli_bootstrap_subparser(
        cls, parser: "ArgumentParser", descriptor: "BootstrapDescriptor"
    ):
        descriptor.op_build_cls.prepare_cli_parser(parser=parser)

    def build_operation(self) -> "BaseCliOperation":
        descriptor = self.get_descriptor()
        operation = descriptor.op_build_cls()
        return operation
