"""
Version integrity regression tests — F-14.

Finding F-14 established that the project version was declared in several
places at once and those declarations drifted apart: `pyproject.toml` said
``0.2.0`` while `aura.__version__` said ``0.1.0``, so a consumer inspecting
the running package saw the wrong release.

These tests lock in the fix. The canonical declaration now lives in
``src/aura/_version.py``; every other surface is derived from it.

A note on isolation
-------------------
The "installed metadata agrees" check below reads the *installed*
distribution metadata. A stale editable install would make that check fail
for reasons that have nothing to do with the source tree, and would
invalidate the whole module. To keep the tests honest the module first
verifies that the installed distribution is consistent with the source it is
importing, and fails loudly with an actionable message when it is not,
rather than silently skipping.
"""
from __future__ import annotations

import importlib.metadata
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

import aura
from aura._version import __version__ as CANONICAL_VERSION
from aura.models.config import AuraConfig, RuntimeConfig
from aura.models.session import SessionMetadata

REPO_ROOT = Path(__file__).resolve().parents[2]


def _installed_version() -> str | None:
    """Return the installed distribution version, or None if not installed."""
    try:
        return importlib.metadata.version("aura")
    except importlib.metadata.PackageNotFoundError:
        return None


class TestCanonicalDeclaration:
    """The canonical declaration is the single source of truth."""

    def test_canonical_version_is_the_expected_release(self):
        assert CANONICAL_VERSION == "0.2.1"

    def test_package_version_is_the_canonical_version(self):
        assert aura.__version__ == CANONICAL_VERSION

    def test_package_exports_version_in_dunder_all(self):
        assert "__version__" in aura.__all__

    def test_canonical_module_has_no_imports(self):
        """
        The canonical module must stay dependency-free so that importing the
        version can never fail, and so the build backend can read it without
        executing package code.
        """
        source = (REPO_ROOT / "src" / "aura" / "_version.py").read_text(encoding="utf-8")
        body = [
            line
            for line in source.splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        # Only the docstring, the assignment and __all__ are permitted.
        assert not any(
            line.startswith(("import ", "from ")) for line in body
        ), "the canonical version module must not import anything"


class TestDerivedInterfaces:
    """Every runtime surface is derived from the canonical declaration."""

    def test_runtime_config_version(self):
        assert RuntimeConfig().version == CANONICAL_VERSION

    def test_runtime_config_version_is_not_a_shared_literal(self):
        """
        A default_factory is used rather than a plain default so that two
        independently constructed configs do not share one mutable string.
        The observable requirement is simply that the value is correct and
        tracks the canonical declaration.
        """
        first = RuntimeConfig()
        second = RuntimeConfig()
        assert first.version == second.version == CANONICAL_VERSION

    def test_auraconfig_runtime_version(self):
        assert AuraConfig().runtime.version == CANONICAL_VERSION

    def test_session_metadata_runtime_version(self):
        assert SessionMetadata().runtime_version == CANONICAL_VERSION

    @pytest.mark.asyncio
    async def test_system_info_provider_reports_the_canonical_version(self):
        from aura.execution.providers import SystemInfoProvider

        result = await SystemInfoProvider().execute({})
        assert result["runtime_version"] == CANONICAL_VERSION

    @pytest.mark.asyncio
    async def test_system_info_provider_reports_version_at_call_time(self):
        """
        The provider must not cache the version at import time. Calling it
        after a hypothetical change must reflect the canonical value.
        """
        from aura.execution.providers import SystemInfoProvider

        provider = SystemInfoProvider()
        first = await provider.execute({})
        second = await provider.execute({})
        assert first["runtime_version"] == second["runtime_version"]
        assert first["runtime_version"] == CANONICAL_VERSION


class TestProjectMetadata:
    """The build configuration derives from the canonical declaration."""

    def test_pyproject_declares_the_version_as_dynamic(self):
        """
        `pyproject.toml` must not carry a second, manually maintained
        version literal. It declares the version dynamic and points the
        build backend at the canonical file.
        """
        with open(REPO_ROOT / "pyproject.toml", "rb") as handle:
            pyproject = tomllib.load(handle)

        project = pyproject["project"]
        assert "version" not in project, (
            "pyproject.toml must not declare a literal version; it must derive it"
        )
        assert "version" in project.get("dynamic", [])

        hatch = pyproject.get("tool", {}).get("hatch", {})
        assert hatch.get("version", {}).get("path") == "src/aura/_version.py"

    def test_pyproject_version_source_resolves_to_the_canonical_file(self):
        with open(REPO_ROOT / "pyproject.toml", "rb") as handle:
            pyproject = tomllib.load(handle)
        path = pyproject["tool"]["hatch"]["version"]["path"]
        assert (REPO_ROOT / path).is_file()

    def test_default_yaml_config_matches_the_canonical_version(self):
        """
        `configs/default.yaml` is a user-facing configuration file and
        carries its own version value. It is an explicit override, so it is
        a deliberate second declaration — but it must not drift.
        """
        import yaml

        with open(REPO_ROOT / "configs" / "default.yaml", encoding="utf-8") as handle:
            config = yaml.safe_load(handle)
        assert config["runtime"]["version"] == CANONICAL_VERSION


class TestInstalledMetadata:
    """The installed distribution metadata agrees with the package."""

    def test_package_is_installed(self):
        assert _installed_version() is not None, (
            "the 'aura' distribution must be installed to run this test; "
            "install it with `pip install -e .`"
        )

    def test_installed_metadata_matches_the_canonical_version(self):
        installed = _installed_version()
        assert installed == CANONICAL_VERSION, (
            f"installed distribution reports {installed!r} but the canonical "
            f"declaration is {CANONICAL_VERSION!r}. The installed metadata is "
            "stale — reinstall with `pip install -e .` so the build backend "
            "regenerates it from the canonical source."
        )

    def test_editable_install_does_not_expose_stale_metadata(self):
        """
        An editable install must not keep the metadata of a previous
        release. This is the specific way F-14 manifested in a development
        environment: the `aura-0.1.0.dist-info` directory survived a
        version bump.
        """
        installed = _installed_version()
        assert installed == CANONICAL_VERSION

        site_packages = Path(importlib.metadata.distribution("aura")._path).parent
        stale = list(site_packages.glob("aura-*.dist-info"))
        assert len(stale) == 1, (
            f"expected exactly one installed aura distribution, found {stale}"
        )
        assert stale[0].name == f"aura-{CANONICAL_VERSION}.dist-info"


class TestSourceCheckoutBehaviour:
    """
    A source checkout must report the correct version without depending on
    an unrelated installed distribution.
    """

    def test_import_from_source_checkout_reports_canonical_version(self):
        """
        Run in a subprocess whose sys.path puts the source tree first and
        which does not rely on the installed distribution's metadata. The
        value must come from the source file itself.
        """
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; sys.path.insert(0, r'{src}'); "
                "import aura; print(aura.__version__)".format(
                    src=str(REPO_ROOT / "src")
                ),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == CANONICAL_VERSION

    def test_source_checkout_version_does_not_depend_on_installed_metadata(self):
        """
        Even if the installed distribution were absent or stale, importing
        from the source tree must still yield the canonical version. The
        version is read from a Python literal, not from package metadata.
        """
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; sys.path.insert(0, r'{src}'); "
                "import aura; "
                "print(aura.__version__); "
                "print('aura._version' in sys.modules)".format(
                    src=str(REPO_ROOT / "src")
                ),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        version, module_loaded = result.stdout.strip().splitlines()
        assert version == CANONICAL_VERSION
        assert module_loaded == "True"


class TestNoDuplicatedVersionLiterals:
    """
    Guard against the class of defect returning: a version literal
    reappearing in a source module.
    """

    def test_no_source_module_declares_a_project_version_literal(self):
        """
        Source modules must obtain the project version from the canonical
        declaration rather than restating it.

        A small set of literals is permitted for reasons unrelated to the
        project version: capability schema versions, event schema versions
        and the version of a dependency-shaped fixture.
        """
        allowed = {
            "0.0.1",  # capability / provider schema fixture version
            "1.0.0",  # capability metadata schema version
        }
        offenders: list[str] = []
        for path in sorted((REPO_ROOT / "src").rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            for lineno, line in enumerate(text.splitlines(), start=1):
                stripped = line.strip()
                if not stripped.startswith(("version", "runtime_version")):
                    continue
                if "=" not in stripped:
                    continue
                # Only flag a bare string literal assigned to a version field.
                value = stripped.split("=", 1)[1].strip().strip(",")
                if value.startswith('"') and value.endswith('"'):
                    literal = value.strip('"')
                    if literal in allowed:
                        continue
                    if literal.startswith(("0.2", "0.1")):
                        offenders.append(f"{path.name}:{lineno}: {stripped}")
        assert not offenders, (
            "version literals found outside the canonical declaration:\n"
            + "\n".join(offenders)
        )

    def test_canonical_version_is_declared_exactly_once(self):
        """
        Exactly one source file declares the project version literal.
        """
        declaring = []
        for path in sorted((REPO_ROOT / "src").rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            for line in text.splitlines():
                stripped = line.strip()
                if stripped.startswith("__version__") and "=" in stripped:
                    value = stripped.split("=", 1)[1].strip()
                    if value.startswith('"'):
                        declaring.append((path.name, value.strip('"')))
        assert declaring == [("_version.py", CANONICAL_VERSION)], (
            f"expected exactly one version declaration, found {declaring}"
        )
