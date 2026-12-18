__all__ = (
    "BuildOperation",
    "ExportOperation",
)

import logging
import typing as t

from py_bootstrap.operations import (
    BaseBuildBootstrapOperation,
    BaseExportBootstrapOperation,
)

if t.TYPE_CHECKING:
    from argparse import ArgumentParser

logger = logging.getLogger(__name__)
DESCRIPTION = "Contains templates for generating Python Applications"


class BuildOperation(BaseBuildBootstrapOperation):
    cli_description = "Generates a new Python Application skeleton"
    cli_argument_name_help = "Specifies name of the application"
    cli_argument_description_help = "Specifies description of the application"

    @classmethod
    def prepare_cli_parser(cls, parser: "ArgumentParser"):
        super().prepare_cli_parser(parser)

    def build_context(self) -> dict[str, str]:
        context = super().build_context()
        return context


class ExportOperation(BaseExportBootstrapOperation):
    cli_description = "Exports Python Application's template files"
