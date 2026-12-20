from py_bootstrap.params import NameParams, Param

DESCRIPTION = "Command of an ingot"


class Params(NameParams):
    description = Param("", cli_help="one line")
