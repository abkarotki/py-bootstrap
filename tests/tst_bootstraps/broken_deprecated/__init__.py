from py_bootstrap.params import Param
from py_bootstrap.params import Params as BaseParams

DESCRIPTION = "A deprecated param with an empty reason"


class Params(BaseParams):
    stale_marker = Param("x", deprecated="")
