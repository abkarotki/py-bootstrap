__all__ = ("RegisterBootstrapOperation",)

import logging
import shutil
import typing as t
from argparse import ArgumentTypeError
from functools import cached_property
from pathlib import Path

from py_bootstrap.base import BaseCliOperation
from py_bootstrap.cache import BootstrapsCache
from py_bootstrap.files_processors import CopyFilesProcessor

if t.TYPE_CHECKING:
    from argparse import ArgumentParser


logger = logging.getLogger(__name__)


class RegisterBootstrapOperation(BaseCliOperation):
    cli_description = "Registers a new bootstrap."

    @classmethod
    def prepare_cli_parser(cls, parser: "ArgumentParser", prefix: str = ""):
        parser.add_argument(
            "--domain",
            dest="bootstrap_domain",
            type=cls.validate_cli_argument_bootstrap_domain,
            required=True,
            help="Specifies domain for registering a bootstrap.",
        )
        parser.add_argument(
            "--name",
            dest="bootstrap_name",
            type=str,
            required=True,
            help="Specifies name of registered bootstrap.",
        )
        parser.add_argument(
            "--source",
            dest="source_path",
            type=cls.validate_cli_argument_source_path,
            required=True,
            help=(
                "Specifies a directory with bootstrap files."
                " Current directory by default."
            ),
        )
        parser.add_argument(
            "-y",
            "--yes-upload",
            dest="upload_confirmation",
            action="store_true",
            help="Do not prompt for confirmation.",
        )

    @classmethod
    def validate_cli_argument_bootstrap_domain(cls, value: str) -> str:
        cache = BootstrapsCache.get_instance()
        if not cache.has_domain(value):
            raise ArgumentTypeError(f"{value} domain does not exist")

        return value

    @classmethod
    def validate_cli_argument_source_path(cls, value: str) -> "Path":
        source_path = Path(value)
        if not source_path.is_absolute():
            source_path = Path.cwd() / source_path

        if not source_path.exists():
            raise ArgumentTypeError(f"{source_path} directory does not exist")

        if not source_path.is_dir():
            raise ArgumentTypeError(f"{source_path} is not a directory")

        return source_path

    @cached_property
    def boostrap_domain(self) -> str:
        return self._cli_namespace.bootstrap_domain

    @cached_property
    def bootstrap_name(self) -> str:
        return self._cli_namespace.bootstrap_name

    @cached_property
    def source_path(self) -> "Path":
        return self._cli_namespace.source_path

    @cached_property
    def upload_confirmation(self) -> bool:
        return self._cli_namespace.upload_confirmation

    @cached_property
    def destination_path(self) -> "Path":
        cache = BootstrapsCache.get_instance()
        domain_descriptor = cache.get_domain_descriptor(name=self.boostrap_domain)
        return domain_descriptor.templates_path / self.bootstrap_name

    def run(self):
        self.validate_source()

        if not self.upload_confirmation:
            answer = input("Do you want to continue? [y/N] ")
            if answer.lower() != "y":
                return

        self.prepare_destination_dir()
        self.populate_destination_dir()

    def validate_source(self):
        descriptor_path = self.source_path / "__init__.py"
        if not descriptor_path.exists():
            logger.error(
                "%r. source directory is not a python package",
                self,
            )
            raise ValueError("Invalid source directory")

    def prepare_destination_dir(self):
        if self.destination_path.exists():
            shutil.rmtree(self.destination_path)

        self.destination_path.mkdir()

    def populate_destination_dir(self):
        processor = CopyFilesProcessor()
        processor.set_source_path(source_path=self.source_path)
        processor.set_destination_path(destination_path=self.destination_path)
        processor.run()
