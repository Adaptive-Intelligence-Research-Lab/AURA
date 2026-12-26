"""One gate for every agent, git hook and CI run.

python scripts/check.py                  full gate
python scripts/check.py --fast           lint, types and architecture rules
python scripts/check.py --install-hooks  run the gate from git, whatever tool commits
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

FAST = [
    ("lint", [PY, "-m", "ruff", "check", "src/", "tests/", "scripts/"]),
    ("types", [PY, "-m", "mypy", "src/aura/", "--ignore-missing-imports"]),
    ("architecture", [PY, "-m", "pytest", "tests/architecture", "-q", "--tb=short"]),
]
FULL = [
    *FAST[:2],
    ("tests", [PY, "-m", "pytest", "tests/", "-q", "--tb=short"]),
    ("probes", [PY, "qa_probe.py"]),
    ("behaviour", [PY, "scripts/drive.py", "all"]),
]
GATE_PATHS = ("tests/architecture/", "scripts/check.py", ".githooks/", ".github/workflows/")


def git(*args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "core.fileMode=false", *args],
        check=False, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
    )
    return done.stdout if done.returncode == 0 else ""


def gate_changes() -> list[str]:
    """Changes that make the gate itself weaker or different, for a human to see."""
    base = git("merge-base", "HEAD", "origin/develop").strip() or "HEAD"
    notes = []
    for line in git("diff", "--name-status", "--no-renames", base).splitlines():
        status, path = line.split("\t", 1)
        if path.startswith(GATE_PATHS):
            notes.append(f"{status}  {path}")
        elif status == "D" and path.startswith("tests/"):
            notes.append(f"{status}  {path}  (test deleted)")
    return notes


def install_hooks() -> int:
    for hook in (ROOT / ".githooks").iterdir():
        text = hook.read_bytes()
        if b"\r\n" in text:
            hook.write_bytes(text.replace(b"\r\n", b"\n"))
        if hook.name.startswith("pre-"):
            hook.chmod(0o755)
    subprocess.run(["git", "config", "core.hooksPath", ".githooks"], cwd=ROOT, check=True)
    print("Hooks installed. Commits run --fast, pushes run the full gate.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fast", action="store_true")
    parser.add_argument("--install-hooks", action="store_true")
    args = parser.parse_args()
    if args.install_hooks:
        return install_hooks()

    missing = [m for m in ("ruff", "mypy", "pytest", "aura") if importlib.util.find_spec(m) is None]
    if missing:
        print(f"Missing in {PY}: {', '.join(missing)}")
        print('Activate the project venv, then run: pip install -e ".[dev]"')
        return 2

    env = {**os.environ, "PYTHONUTF8": "1"}
    failed = []
    for name, command in FAST if args.fast else FULL:
        start = time.perf_counter()
        done = subprocess.run(
            command, check=False, cwd=ROOT, env=env, text=True, encoding="utf-8", errors="replace",
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        ok = done.returncode == 0
        print(f"{'PASS' if ok else 'FAIL'}  {name:<13}{time.perf_counter() - start:5.1f}s", flush=True)
        if not ok:
            failed.append(name)
            print("\n".join("      " + line for line in done.stdout.splitlines()[-40:]))

    if notes := gate_changes():
        print("\nNEEDS NOBI'S APPROVAL: this branch changes the gate itself")
        print("\n".join("      " + note for note in notes))
    print(f"\n{'GATE FAILED: ' + ', '.join(failed) if failed else 'GATE PASSED'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
