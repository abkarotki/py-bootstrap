import logging
import os
from unittest import TestCase, mock

from py_bootstrap.utils.log import get_logger_level_from_env

ENV_NAME = "PY_BOOTSTRAP_TST_LOGGER_LEVEL"


class GetLoggerLevelFromEnvTestCase(TestCase):

    def _call(self, getenv_result, default: int = logging.WARNING) -> int:
        with mock.patch.object(
            os, "getenv", side_effect=lambda name, dflt: getenv_result
        ) as mocked:
            result = get_logger_level_from_env(ENV_NAME, default)
        mocked.assert_called_once_with(ENV_NAME, default)
        return result

    def _call_unset(self, default: int = logging.WARNING) -> int:
        # Real ``getenv`` hands the int ``default`` straight back when unset.
        return self._call(getenv_result=default, default=default)

    def test_env_not_set_returns_default(self):
        assert self._call_unset() == logging.WARNING

    def test_env_not_set_returns_default_even_when_default_is_not_a_level(self):
        assert self._call_unset(default=999) == 999

    def test_valid_level_names(self):
        assert self._call("DEBUG") == logging.DEBUG
        assert self._call("INFO") == logging.INFO
        assert self._call("ERROR") == logging.ERROR
        assert self._call("WARN", default=logging.DEBUG) == logging.WARNING
        assert self._call("NOTSET") == logging.NOTSET

    def test_valid_level_name_case_insensitive(self):
        assert self._call("debug") == logging.DEBUG
        assert self._call("info") == logging.INFO
        assert self._call("warning") == logging.WARNING
        assert self._call("error") == logging.ERROR

    def test_valid_level_value(self):
        assert self._call(10) == logging.DEBUG
        assert self._call(20) == logging.INFO
        assert self._call(30) == logging.WARNING
        assert self._call(40) == logging.ERROR

    def test_unknown_level_name_returns_default(self):
        assert self._call("VERBOSE") == logging.WARNING
        assert self._call("verbose") == logging.WARNING

    def test_unknown_level_value_returns_default(self):
        assert self._call(15) == logging.WARNING

    def test_empty_string_returns_default(self):
        assert self._call("") == logging.WARNING
