__all__ = ("GenerateFilesProcessor",)

import logging
import typing as t
from pathlib import Path

from .base import BaseFilesProcessor

if t.TYPE_CHECKING:
    ...


logger = logging.getLogger(__name__)


class GenerateFilesProcessor(BaseFilesProcessor):
    _context: dict[str, str]

    def set_context(self, value: dict[str, str]):
        self._context = value

    def generate_content_from_template(self, template: str) -> str:
        return template.format(**self._context)

    def process_directory(self, rel_path: "Path", dir_name: str):
        path = self._destination_path.joinpath(rel_path, dir_name)
        path = Path(
            self.generate_content_from_template(template=path.as_posix())
        )
        path.mkdir(parents=True, exist_ok=True)

    def check_file_for_processing(
        self, rel_path: "Path", file_name: str
    ) -> bool:
        return file_name.endswith(".tmpl")

    def process_file(self, rel_path: "Path", file_name: str):
        source_path = self._source_path.joinpath(rel_path, file_name)

        file_name = file_name.removesuffix(".tmpl")
        destination_path = self._destination_path.joinpath(rel_path, file_name)
        destination_path = Path(
            self.generate_content_from_template(
                template=destination_path.as_posix()
            )
        )

        origin_content = source_path.read_text()
        prepared_content = self.generate_content_from_template(
            template=origin_content
        )
        destination_path.write_text(prepared_content)
