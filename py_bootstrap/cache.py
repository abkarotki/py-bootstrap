__all__ = (
    "BootstrapDescriptor",
    "BootstrapsCache",
)

import logging
import re
import typing as t
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import import_module
from importlib.metadata import entry_points
from pathlib import Path

if t.TYPE_CHECKING:
    from importlib.metadata import EntryPoint
    from types import ModuleType

    from py_bootstrap.base import BaseCliOperation


logger = logging.getLogger(__name__)


@dataclass(slots=True)
class BootstrapDescriptor:
    name: str
    description: str
    op_build_cls: type["BaseCliOperation"]
    op_export_cls: type["BaseCliOperation"]
    template_path: "Path"
    # return Path(self.__class__.__file__).parent


@dataclass(slots=True)
class DomainBootstrapsDescriptor:
    name: str
    description: str
    templates_path: "Path"
    descriptors: list["BootstrapDescriptor"] = field(default_factory=list)


class BootstrapsFinder:
    entry_point_group_name = "py_bootstrap_templates"
    domain_directory_name_cre = re.compile(r"^[a-z]\w+$")

    def find(self) -> list["DomainBootstrapsDescriptor"]:
        # iterates over all pyproject.toml/project.entry-points.py_bootstrap_templates
        res: list["DomainBootstrapsDescriptor"] = []
        for domain_entry_point in entry_points(
            group=self.entry_point_group_name
        ):
            # EntryPoint(
            #   name=<key in project.entry-points.py_bootstrap_templates>,
            #   value=<path to a directory with bootstraps templates>,
            #   group='py_bootstrap_templates'  # or another
            #   )
            logger.debug("%r. found entry-point: %r.", self, domain_entry_point)
            try:
                domain_descriptor = self.find_domain_bootstraps(
                    entry_point=domain_entry_point
                )
                res.append(domain_descriptor)
            except Exception as err:
                logger.warning("%r. preparing %r domain descriptor error: %r. skip", self, domain_entry_point.name, err, exc_info=True)
                continue
        return res

    def find_domain_bootstraps(
        self, entry_point: "EntryPoint"
    ) -> "DomainBootstrapsDescriptor":
        domain_module = entry_point.load()
        domain_descriptor = self.build_domain_descriptor(entry_point=entry_point, module=domain_module)
        _, sub_dirs, _ = list(domain_descriptor.templates_path.walk())[0]
        for dir_name in sorted(sub_dirs):
            try:
                bootstrap_path = domain_descriptor.templates_path / dir_name
                if not self.check_bootstrap_directory(path=bootstrap_path):
                    continue

                import_path = f"{entry_point.value}.{dir_name}"
                bootstrap_module = import_module(import_path)
                descriptor = self.build_bootstrap_descriptor(name=dir_name, module=bootstrap_module)

                domain_descriptor.descriptors.append(descriptor)
            except Exception as err:
                logger.warning("%r. preparing %r.%r bootstrap descriptor error: %r.", self, domain_descriptor.name, dir_name, err, exc_info=True)
        return domain_descriptor

    def build_domain_descriptor(self, entry_point: "EntryPoint", module: "ModuleType") -> "DomainBootstrapsDescriptor":
        templates_path = Path(module.__file__).parent
        description = getattr(module, "DESCRIPTION", "")
        domain_descriptor = DomainBootstrapsDescriptor(
            name=entry_point.name,
            description=description,
            templates_path=templates_path,
        )
        logger.debug("%r. prepared domain descriptor: %r.", self, domain_descriptor.name)
        return domain_descriptor

    def build_bootstrap_descriptor(self, name: str, module: "ModuleType") -> "BootstrapDescriptor":
        description = getattr(module, "DESCRIPTION", "")
        op_build_cls = getattr(module, "BuildOperation")
        op_export_cls = getattr(module, "ExportOperation")
        template_path = Path(module.__file__).parent
        descriptor = BootstrapDescriptor(
            name=name,
            description=description,
            op_build_cls=op_build_cls,
            op_export_cls=op_export_cls,
            template_path=template_path,
        )
        logger.debug("%r. prepared bootstrap descriptor: %r.", self, descriptor.name)
        return descriptor

    def check_bootstrap_directory(self, path: "Path") -> bool:
        if not self.domain_directory_name_cre.match(path.name):
            logger.debug("%r. invalid directory name: %r. skip", self, path.name)
            return False

        descriptor_path = path / "__init__.py"
        if not descriptor_path.is_file():
            logger.error("%r. not a descriptor: %r.", self, descriptor_path)
            raise ValueError("Invalid bootstrap descriptor")

        return True


class BootstrapsCache:

    @classmethod
    @lru_cache
    def get_instance(cls) -> t.Self:
        return cls()

    _cache: dict[str, "DomainBootstrapsDescriptor"]
    _descriptors_index: dict[str, dict[str, "BootstrapDescriptor"]]

    def __init__(self):
        finder = BootstrapsFinder()
        self._cache = {d.name: d for d in finder.find()}
        self._descriptors_index = {}
        for domain_name, domain_descriptor in self._cache.items():
            descriptors = self._descriptors_index.setdefault(domain_name, {})
            for descriptor in domain_descriptor.descriptors:
                descriptors[descriptor.name] = descriptor

    def get_domain_names(self) -> t.Iterable[str]:
        return iter(self._cache.keys())

    def get_domain_descriptors(self) -> t.Iterable["DomainBootstrapsDescriptor"]:
        return iter(self._cache.values())

    def has_domain(self, name: str) -> bool:
        return name in self._cache

    def get_domain_descriptor(self, name: str) -> "DomainBootstrapsDescriptor":
        try:
            return self._cache[name]
        except KeyError:
            raise Exception(f"Unknown bootstrap {name} domain")

    def get_descriptors(
        self, domain: str
    ) -> t.Iterable["BootstrapDescriptor"]:
        try:
            return iter(self._cache[domain].descriptors)
        except KeyError:
            raise Exception(f"Unknown bootstrap {domain} domain")

    def get_descriptor(self, domain: str, name: str) -> "BootstrapDescriptor":
        try:
            return self._descriptors_index[domain][name]
        except KeyError:
            raise Exception(
                f"Unknown bootstrap {domain} domain and/or {name} descriptor"
            )
