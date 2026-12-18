__all__ = ("get_logger_level_from_env",)

import logging
import os
import typing as t

if t.TYPE_CHECKING:
    ...


def get_logger_level_from_env(
    name: str = "PY_BOOTSTRAP_LOGGER_LEVEL", default: int = logging.WARNING
) -> int:
    _m = logging.getLevelNamesMapping()
    _env_val = os.getenv(name, default)

    if isinstance(_env_val, int):
        return _env_val if _env_val in _m.values() else default
    return _m.get(_env_val.upper(), default)
