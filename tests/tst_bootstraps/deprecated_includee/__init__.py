from py_bootstrap.params import Param
from py_bootstrap.params import Params as BaseParams

DESCRIPTION = "An includee that keeps a deprecated param for its includers"


class Params(BaseParams):
    new = Param("fresh", cli_help="the current name")
    old = Param("legacy", deprecated="use @NEW@")
