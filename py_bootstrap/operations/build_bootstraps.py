__all__ = ("BaseBuildBootstrapOperation",)

import logging
import typing as t

from py_bootstrap.base import BaseCliOperation

if t.TYPE_CHECKING:
    from argparse import ArgumentParser


logger = logging.getLogger(__name__)


class BaseBuildBootstrapOperation(BaseCliOperation):
    # TODO: real build execution (run/build_context/destination handling)
    # is ported later; for now this only satisfies CLI parser construction.

    @classmethod
    def prepare_cli_parser(cls, parser: "ArgumentParser", prefix: str = ""): ...
