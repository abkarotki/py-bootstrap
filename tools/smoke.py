from __future__ import annotations

import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

BIN = Path(sys.executable).parent
EXPECTED = ("application", "package", "bootstrap")


def run(*args: str) -> str:
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode:
        sys.exit(
            f"smoke: `{' '.join(args)}` exited {result.returncode}\n"
            f"{result.stdout}{result.stderr}"
        )
    return result.stdout


def main() -> None:
    listed = run(str(BIN / "bootstrap"), "list")
    missing = [name for name in EXPECTED if f"{name}:" not in listed]
    if missing:
        sys.exit(
            f"smoke: `bootstrap list` is missing {', '.join(missing)}\n"
            f"--- output ---\n{listed}"
        )

    print(f"smoke: ok - `bootstrap list` shows {', '.join(EXPECTED)}")
    print(f"smoke: installed version reports {version('ak-py-bootstrap')}")


if __name__ == "__main__":
    main()
