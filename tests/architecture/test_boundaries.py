"""Architecture rules as executable checks.

Each failure message says how to fix the cause. The layering is ADR-001.
Changing a rule here is an architecture decision, so it needs an ADR.
"""
from __future__ import annotations

import ast
import re
import sys
import tomllib
from pathlib import Path

import pytest

from aura.runtime.kernel import AURARuntime

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src" / "aura"
MODULES = sorted(PACKAGE.rglob("*.py"))

BUS = "aura.runtime.event_bus"
SHARED = ("aura.models", "aura._version")

# First matching prefix wins. A module may always import its own package.
LAYERS: list[tuple[str, tuple[str, ...]]] = [
    ("aura.__main__", ("aura",)),
    ("aura._version", ()),
    ("aura.models", ("aura._version",)),
    ("aura.observability", SHARED),
    ("aura.runtime.kernel", ("aura",)),
    ("aura.runtime.event_bus", SHARED),
    ("aura.runtime.governance", SHARED),
    ("aura.runtime.registry", SHARED),
    ("aura.runtime.state", SHARED),
    ("aura.runtime.session", (*SHARED, BUS)),
    ("aura.runtime.context", (*SHARED, BUS)),
    ("aura.runtime.scheduler", (*SHARED, BUS)),
    ("aura.runtime.resources", (*SHARED, BUS)),
    ("aura.execution.providers", SHARED),
    ("aura.execution", (*SHARED, BUS, "aura.runtime.governance")),
]

OFFLINE_LAYERS = ("aura.models", "aura.runtime")
NOT_OFFLINE = {
    "aiohttp", "anthropic", "ftplib", "http", "httpx", "ollama", "openai", "platform",
    "psutil", "requests", "smtplib", "socket", "ssl", "subprocess", "torch",
    "transformers", "urllib", "websockets", "xmlrpc",
}

IMPORT_NAMES = {"pyyaml": "yaml"}

PLACEHOLDERS = (
    "cognition", "execution", "interaction", "runtime", "sdk", "storage",
    "src/cognition", "src/execution", "src/interaction", "src/runtime", "src/storage",
)

V01_API = {
    "event_bus", "state_manager", "governance", "registry", "executor", "initialize",
    "start", "execute", "register_capability", "health", "stop", "get_state",
}

# Suppressions that existed when this check was added. The numbers only go down.
SUPPRESSION_BUDGET = {
    "aura.runtime.scheduler.scheduler": 3,
    "aura.execution.executor": 2,
}


def name_of(path: Path) -> str:
    parts = path.relative_to(PACKAGE.parent).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def imports_of(path: Path) -> list[tuple[int, str]]:
    """Every imported module as an absolute name, with its line."""
    package = path.relative_to(PACKAGE.parent).parent.parts
    found: list[tuple[int, str]] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found += [(node.lineno, alias.name) for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = list(package[: len(package) - node.level + 1]) if node.level else []
            module = ".".join(base + ([node.module] if node.module else []))
            if module in ("aura", "aura.runtime"):
                found += [(node.lineno, f"{module}.{alias.name}") for alias in node.names]
            else:
                found.append((node.lineno, module))
    return found


def within(module: str, prefix: str) -> bool:
    return module == prefix or module.startswith(prefix + ".")


def layer_of(module: str) -> tuple[str, tuple[str, ...]] | None:
    return next((layer for layer in LAYERS if within(module, layer[0])), None)


def ids(path: Path) -> str:
    return name_of(path)


@pytest.mark.parametrize("path", MODULES, ids=ids)
def test_layers(path: Path) -> None:
    module = name_of(path)
    if path.name == "__init__.py" and module in ("aura", "aura.runtime", "aura.execution"):
        return
    layer = layer_of(module)
    assert layer is not None, (
        f"{module} belongs to no layer. Decide which layers it may import, record that in an ADR, "
        "and add it to LAYERS in this file."
    )
    prefix, allowed = layer
    for line, target in imports_of(path):
        if not within(target, "aura") or any(within(target, ok) for ok in (prefix, *allowed)):
            continue
        pytest.fail(
            f"{path.relative_to(ROOT).as_posix()}:{line} imports {target}, which {prefix} may not use. "
            "Take the dependency through the constructor and wire it in runtime/kernel.py, publish an "
            "event, or move the shared type to models/.",
            pytrace=False,
        )


@pytest.mark.parametrize("path", [p for p in MODULES if name_of(p).startswith(OFFLINE_LAYERS)], ids=ids)
def test_kernel_stays_offline(path: Path) -> None:
    for line, target in imports_of(path):
        if target.split(".")[0] in NOT_OFFLINE:
            pytest.fail(
                f"{path.relative_to(ROOT).as_posix()}:{line} imports {target}. The kernel never touches the "
                "network, a model or the host. Put this in a CapabilityProvider under execution/providers/.",
                pytrace=False,
            )


def test_third_party_imports_are_declared() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    names = [re.split(r"[^A-Za-z0-9_-]", dep)[0].lower() for dep in project["dependencies"]]
    declared = {IMPORT_NAMES.get(name, name.replace("-", "_")) for name in names}
    for path in MODULES:
        for line, target in imports_of(path):
            top = target.split(".")[0]
            assert top in declared | {"aura"} or top in sys.stdlib_module_names, (
                f"{path.relative_to(ROOT).as_posix()}:{line} imports {top}, which pyproject.toml does not declare. "
                "Use the standard library, or ask Nobi before adding a runtime dependency."
            )


def test_placeholder_folders_hold_no_code() -> None:
    stray = [p.relative_to(ROOT).as_posix() for d in PLACEHOLDERS for p in (ROOT / d).rglob("*.py")]
    assert not stray, f"{stray}: these folders are placeholders and are not packaged. Move the code to src/aura/."


def test_v01_public_api_survives() -> None:
    missing = sorted(V01_API - set(dir(AURARuntime)))
    assert not missing, f"AURARuntime lost {missing}. ADR-001 makes the v0.1 API a contract. Restore the names."


@pytest.mark.parametrize("path", MODULES, ids=ids)
def test_suppressions_only_go_down(path: Path) -> None:
    count = len(re.findall(r"#\s*(?:type:\s*ignore|noqa)", path.read_text(encoding="utf-8")))
    budget = SUPPRESSION_BUDGET.get(name_of(path), 0)
    assert count <= budget, (
        f"{path.relative_to(ROOT).as_posix()} has {count} suppressions and is allowed {budget}. "
        "Fix the type or the lint error instead of silencing it."
    )


def test_agent_instructions_stay_short() -> None:
    lines = (ROOT / "AGENTS.md").read_text(encoding="utf-8").splitlines()
    assert len(lines) <= 120, (
        f"AGENTS.md is {len(lines)} lines and the limit is 120. Turn a rule into a check here, or cut one."
    )
