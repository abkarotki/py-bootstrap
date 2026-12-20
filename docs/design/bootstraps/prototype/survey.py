"""What the real bootstraps need, by the placeholders their templates use.

    uv run python docs/design/bootstraps/prototype/survey.py [DIR ...]

Each DIR holds bootstraps (a subdirectory with `__entry_point__.py` each),
by default those of this repository and of the ingots. The old `{name}`
placeholders are read as `@NAME@`, the old `{{`/`}}` as literal braces, the
prefix `{empty}` as `dot-`: the move of a template to the new syntax.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import proto  # noqa: E402

OLD = re.compile(r"(?<!\{)\{([a-z_]+)\}(?!\})")
HERE = Path(__file__).resolve()
ROOT = HERE.parents[4]
DEFAULT = [
    ROOT / "py_bootstrap/templates",
    ROOT.parent / "ingots-libs/ingots-current/ingots/py_bootstrap/templates",
]
KNOWN_OLD = {"empty"}  # the old trick for dotfiles: `dot-` now


class Known(
    proto.NameParams,
    proto.DescriptionParams,
    proto.AuthorParams,
    proto.DateParams,
    proto.PythonVersionParams,
    proto.RepoParams,
):
    """The built-in mixins, and the old names of the date."""

    date_today = proto.Param(default="2026-12-20")
    date_year = proto.Param(default="2026")


RENAMED = {
    "python_major": "python_version_major",
    "python_minor": "python_version_minor",
}
"""Names of the 0.x templates that the new core spells otherwise."""


def old_names(text: str) -> set[str]:
    names = set(OLD.findall(text)) - KNOWN_OLD
    return {RENAMED.get(name, name) for name in names}


def survey(directory: Path) -> None:
    print(f"\n{directory}")
    for root in sorted(directory.iterdir()):
        if not (root / "__entry_point__.py").is_file():
            continue
        used: set[str] = set()
        braces = 0
        for src in root.rglob("*"):
            if not src.is_file() or "__pycache__" in src.parts:
                continue
            rel = src.relative_to(root)
            used |= old_names(rel.as_posix())
            if src.name.endswith(".tmpl"):
                text = src.read_text()
                used |= old_names(text)
                braces += text.count("{{") + text.count("}}")
        c = proto.classify(Known, used)
        required = [p.name for p in c.required]
        optional = [p.name for p in c.optional]
        unknown = c.unknown
        print(
            f"  {root.name:22} requires {required}"
            f"  optional {optional}"
            + (f"  unknown {unknown}" if unknown else "")
            + (f"  ({braces} escaped braces)" if braces else "")
        )


if __name__ == "__main__":
    for d in [Path(a) for a in sys.argv[1:]] or DEFAULT:
        if d.is_dir():
            survey(d)
