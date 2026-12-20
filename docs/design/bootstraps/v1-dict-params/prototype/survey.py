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
ROOT = HERE.parents[5]
DEFAULT = [
    ROOT / "py_bootstrap/templates",
    ROOT.parent / "ingots-libs/ingots-current/ingots/py_bootstrap/templates",
]
# what the old tools computed or took by option, in the names of the new
KNOWN_OLD = {"empty"}


def old_names(text: str) -> set[str]:
    return set(OLD.findall(text)) - KNOWN_OLD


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
        # what a bootstrap that declares its own params would add
        extra = {
            "author": proto.Param("author", ""),
            "author_email": proto.Param("author_email", ""),
            "repo": proto.Param("repo", ""),
            "date_today": proto.Param("date_today", ""),
            "date_year": proto.Param("date_year", ""),
        }
        params = {**proto.BUILTIN, **extra}
        values = proto.Values(params, {})
        required, optional, unknown = [], [], []
        for name in sorted(used):
            if name not in params:
                unknown.append(name)
                continue
            try:
                values[name]
                optional.append(name)
            except proto.Missing as miss:
                key = str(miss.args[0])
                required.append(key if key in params else name)
        print(
            f"  {root.name:22} requires {sorted(set(required))}"
            f"  optional {optional}"
            + (f"  unknown {unknown}" if unknown else "")
            + (f"  ({braces} escaped braces)" if braces else "")
        )


if __name__ == "__main__":
    for d in [Path(a) for a in sys.argv[1:]] or DEFAULT:
        if d.is_dir():
            survey(d)
