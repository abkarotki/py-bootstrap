__all__ = ("BaseExportBootstrapOperation",)

import logging
import typing as t

from py_bootstrap.base import BaseCliOperation

if t.TYPE_CHECKING:
    from argparse import ArgumentParser


logger = logging.getLogger(__name__)


class BaseExportBootstrapOperation(BaseCliOperation):
    # TODO: real export execution (run/destination handling) is ported
    # later; for now this only satisfies CLI parser construction.

    @classmethod
    def prepare_cli_parser(cls, parser: "ArgumentParser", prefix: str = ""): ...
