"""Raises every `name==version` pin in requirements.txt to the newest release that installs on Python 3.13 / Windows.

Used by the refresh-requirements workflow, which then regenerates packaging/requirements.lock. Needs uv on the PATH.
"""
import re
import subprocess
import sys
from pathlib import Path

PIN = re.compile(r"^([A-Za-z0-9_.\-]+)==(\S+)\s*$")
ROOT = Path(__file__).resolve().parent.parent


def newest(names: list) -> dict:
    out = subprocess.run(
        ["uv", "pip", "compile", "-", "--upgrade", "--python-version", "3.13",
         "--python-platform", "x86_64-pc-windows-msvc", "--no-header", "-q"],
        input="\n".join(names), capture_output=True, text=True, check=True).stdout
    found = {}
    for line in out.splitlines():
        m = PIN.match(line)
        if m:
            found[m.group(1).lower().replace("_", "-")] = m.group(2)
    return found


def main() -> int:
    path = ROOT / "requirements.txt"
    lines = path.read_text(encoding="utf-8").splitlines()
    names = [m.group(1) for m in map(PIN.match, lines) if m]
    latest = newest(names)
    changed = []
    for i, line in enumerate(lines):
        m = PIN.match(line)
        new = latest.get(m.group(1).lower().replace("_", "-")) if m else None
        if new and new != m.group(2):
            lines[i] = f"{m.group(1)}=={new}"
            changed.append(f"{m.group(1)} {m.group(2)} -> {new}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(changed) or "requirements.txt already has the newest versions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
