from py_bootstrap.params import Params as BaseParams

DESCRIPTION = "An includer whose template names a deprecated param"
INCLUDES = ["../deprecated_includee"]


class Params(BaseParams): ...
