from py_bootstrap.params import NameParams, Param, git_config

DESCRIPTION = "Authors of a project"


class Params(NameParams):
    author = Param(git_config("user.name"))
    author_email = Param(git_config("user.email"))
