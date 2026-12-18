__all__ = ("ListBootstrapsOperation",)

import logging
import typing as t

from py_bootstrap.base import BaseCliOperation
from py_bootstrap.cache import BootstrapsCache

if t.TYPE_CHECKING:
    from argparse import ArgumentParser


logger = logging.getLogger(__name__)


class ListBootstrapsOperation(BaseCliOperation):
    cli_description = "Prints brief info for every found bootstrap"

    @classmethod
    def prepare_cli_parser(cls, parser: "ArgumentParser"): ...

    _cache: BootstrapsCache

    def run(self):
        self._cache = BootstrapsCache.get_instance()
        for domain in self._cache.get_domain_names():
            try:
                self.render_domain_bootstraps(domain=domain)
            except Exception as err:
                logger.warning(
                    "%r. render %r domain info error: %r.", self, domain, err
                )

    def render_domain_bootstraps(self, domain: str):
        print(f"{domain}:")
        for descriptor in self._cache.get_descriptors(domain=domain):
            print(f"    {descriptor.name}: {descriptor.description}")
