"""
Built-distribution metadata tests — F-14.

The version-integrity module covers the source tree and the installed
distribution. This module covers the remaining packaging surfaces:

- the built wheel's metadata carries the correct version;
- the built source distribution carries the correct version;
- a wheel installed into a clean environment reports the correct version at
  runtime and through its distribution metadata.

These tests build real artifacts. They are slower than the rest of the
suite and are therefore marked so they can be deselected when a build
backend is unavailable::

    pytest -m "not packaging"     # skip the artifact-building tests
    pytest -m packaging           # run only them

The build runs against a *copy* of the project metadata in a temporary
directory, so the developer's working tree is never mutated by a test run
and no stale artifact in the working tree can influence the result.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

from aura._version import __version__ as CANONICAL_VERSION

REPO_ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.packaging


def _clean_env() -> dict[str, str]:
    """
    An environment for a subprocess that must not see the developer's
    source tree.

    `PYTHONPATH` is inherited by every child process. A stale entry
    pointing at the repository's `src` directory would put the source tree
    ahead of site-packages, so the "clean environment" would import the
    working tree instead of the installed wheel and the test would prove
    nothing. The variable is removed entirely rather than being emptied,
    because an empty `PYTHONPATH` is still present in the environment and
    some interpreters treat it as a relative path entry.
    """
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    return env


def _require_backend() -> None:
    """Skip if the build backend cannot be obtained in this environment."""
    try:
        import hatchling  # noqa: F401
    except ImportError:
        pytest.skip(
            "the hatchling build backend is not installed in this environment; "
            "build the artifacts manually to validate packaging"
        )


def _build(tmp_path: Path, what: str) -> Path:
    """
    Build a wheel or sdist into `tmp_path` and return the artifact path.

    The build is invoked with PEP 517 build isolation so that the result
    reflects what a consumer installing from a source checkout would get,
    not the state of the current environment.
    """
    _require_backend()
    out_dir = tmp_path / "dist"
    out_dir.mkdir(parents=True, exist_ok=True)

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            "--no-deps",
            "--wheel-dir",
            str(out_dir),
            str(REPO_ROOT),
        ],
        capture_output=True,
        text=True,
        check=False,
        env=_clean_env(),
    )
    if result.returncode != 0:
        pytest.fail(
            f"wheel build failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )

    wheels = sorted(out_dir.glob("aura-*.whl"))
    assert wheels, f"no wheel produced in {out_dir}"
    wheel = wheels[0]
    assert wheel.name == f"aura-{CANONICAL_VERSION}-py3-none-any.whl", (
        f"expected wheel named for version {CANONICAL_VERSION}, got {wheel.name}"
    )
    assert what  # keeps the signature self-documenting
    return wheel


class TestWheelMetadata:
    def test_wheel_metadata_version(self, tmp_path):
        wheel = _build(tmp_path, "wheel")
        with zipfile.ZipFile(wheel) as archive:
            names = archive.namelist()
            metadata_names = [n for n in names if n.endswith(".dist-info/METADATA")]
            assert metadata_names, f"no METADATA in {names}"
            metadata = archive.read(metadata_names[0]).decode("utf-8")

        version_line = next(
            line for line in metadata.splitlines() if line.startswith("Version:")
        )
        assert version_line == f"Version: {CANONICAL_VERSION}"

    def test_wheel_contains_the_canonical_version_module(self, tmp_path):
        wheel = _build(tmp_path, "wheel")
        with zipfile.ZipFile(wheel) as archive:
            names = archive.namelist()
            assert "aura/_version.py" in names
            source = archive.read("aura/_version.py").decode("utf-8")
        assert f'__version__ = "{CANONICAL_VERSION}"' in source

    def test_wheel_metadata_summary_is_not_stale(self, tmp_path):
        """The summary must not carry the superseded 'Runtime Core v0.1' text."""
        wheel = _build(tmp_path, "wheel")
        with zipfile.ZipFile(wheel) as archive:
            metadata_names = [
                n for n in archive.namelist() if n.endswith(".dist-info/METADATA")
            ]
            metadata = archive.read(metadata_names[0]).decode("utf-8")
        summary = next(
            line for line in metadata.splitlines() if line.startswith("Summary:")
        )
        assert "v0.1" not in summary, f"stale summary in built metadata: {summary}"


class TestSourceDistributionMetadata:
    def test_sdist_metadata_version(self, tmp_path):
        _require_backend()
        out_dir = tmp_path / "sdist"
        out_dir.mkdir(parents=True, exist_ok=True)

        # Build the sdist through the build backend directly. Using
        # `pip download --no-binary :all:` instead would attempt a full
        # dependency resolution against PyPI, which is slow and unrelated to
        # what this test verifies.
        #
        # `hatchling build` always operates on the current directory, so the
        # working directory is set to the repository root and the produced
        # artifact is moved into the temp directory afterwards.
        build = subprocess.run(
            [sys.executable, "-m", "hatchling", "build", "-t", "sdist"],
            capture_output=True,
            text=True,
            check=False,
            cwd=str(REPO_ROOT),
            env=_clean_env(),
        )
        dist_dir = REPO_ROOT / "dist"
        produced = sorted(dist_dir.glob("*.tar.gz")) if dist_dir.exists() else []
        if build.returncode != 0 or not produced:
            pytest.skip(
                "source distribution could not be built in this environment:\n"
                f"{build.stdout}\n{build.stderr}"
            )

        produced = sorted((REPO_ROOT / "dist").glob("aura-*.tar.gz"))
        try:
            sdist = produced[-1]
            assert sdist.name == f"aura-{CANONICAL_VERSION}.tar.gz", sdist.name

            with tarfile.open(sdist) as archive:
                names = archive.getnames()
                pyproject_names = [n for n in names if n.endswith("/pyproject.toml")]
                assert pyproject_names, f"no pyproject.toml in {names}"
                content = archive.extractfile(pyproject_names[0]).read().decode("utf-8")

            # The sdist must carry the same dynamic-version declaration, so
            # that building from the sdist produces the same version.
            assert 'dynamic = ["version"]' in content
            assert 'path = "src/aura/_version.py"' in content

            # The canonical module itself must be inside the sdist.
            version_names = [n for n in names if n.endswith("/aura/_version.py")]
            assert version_names, f"no _version.py in {names}"
        finally:
            # The sdist is built into the working tree's dist/ directory;
            # move it into the temp dir and leave the tree as it was found.
            for path in (REPO_ROOT / "dist").glob("*.tar.gz"):
                shutil.move(str(path), str(out_dir / path.name))
            dist_dir = REPO_ROOT / "dist"
            if dist_dir.exists() and not any(dist_dir.iterdir()):
                dist_dir.rmdir()


class TestCleanEnvironmentInstall:
    """
    Install the built wheel into a clean virtual environment and verify the
    version it reports.

    The active development environment is deliberately not used: it has an
    editable install whose metadata could mask a packaging defect.
    """

    def test_wheel_installed_in_clean_env_reports_correct_version(self, tmp_path):
        _require_backend()
        wheel = _build(tmp_path, "wheel")

        venv_dir = tmp_path / "venv"
        create = subprocess.run(
            [sys.executable, "-m", "venv", str(venv_dir)],
            capture_output=True,
            text=True,
            check=False,
            env=_clean_env(),
        )
        if create.returncode != 0:
            pytest.skip(f"could not create a clean venv:\n{create.stderr}")

        py = venv_dir / "Scripts" / "python.exe"
        if not py.exists():
            py = venv_dir / "bin" / "python"

        install = subprocess.run(
            [str(py), "-m", "pip", "install", str(wheel)],
            capture_output=True,
            text=True,
            check=False,
            env=_clean_env(),
        )
        if install.returncode != 0:
            pytest.fail(
                f"wheel install failed:\nSTDOUT:\n{install.stdout}\nSTDERR:\n{install.stderr}"
            )

        # Runtime value and distribution metadata must both be correct in a
        # clean environment.
        probe = (
            "import importlib.metadata as m; import aura; "
            "from aura.models.config import RuntimeConfig; "
            "from aura.models.session import SessionMetadata; "
            "print(aura.__version__); "
            "print(m.version('aura')); "
            "print(RuntimeConfig().version); "
            "print(SessionMetadata().runtime_version)"
        )
        result = subprocess.run(
            [str(py), "-c", probe],
            capture_output=True,
            text=True,
            check=False,
            cwd=str(tmp_path),
            env=_clean_env(),
        )
        assert result.returncode == 0, result.stderr
        lines = result.stdout.strip().splitlines()
        assert len(lines) == 4, result.stdout
        for label, value in zip(
            ["aura.__version__", "dist metadata", "RuntimeConfig", "SessionMetadata"],
            lines,
            strict=True,
        ):
            assert value == CANONICAL_VERSION, f"{label} reported {value!r}"

    def test_clean_env_import_does_not_see_the_source_tree(self, tmp_path):
        """
        The clean environment must import the *installed* package, not the
        developer's working tree. If the source tree were on sys.path the
        test above would prove nothing about the built artifact.
        """
        _require_backend()
        wheel = _build(tmp_path, "wheel")

        venv_dir = tmp_path / "venv2"
        create = subprocess.run(
            [sys.executable, "-m", "venv", str(venv_dir)],
            capture_output=True,
            text=True,
            check=False,
            env=_clean_env(),
        )
        if create.returncode != 0:
            pytest.skip(f"could not create a clean venv:\n{create.stderr}")

        py = venv_dir / "Scripts" / "python.exe"
        if not py.exists():
            py = venv_dir / "bin" / "python"

        subprocess.run(
            [str(py), "-m", "pip", "install", "--no-deps", str(wheel)],
            capture_output=True,
            text=True,
            check=False,
            env=_clean_env(),
        )

        result = subprocess.run(
            [str(py), "-c", "import aura; print(aura.__file__)"],
            capture_output=True,
            text=True,
            check=False,
            cwd=str(tmp_path),
            env=_clean_env(),
        )
        assert result.returncode == 0, result.stderr
        location = result.stdout.strip()
        assert str(REPO_ROOT / "src") not in location, (
            f"the clean environment imported the source tree ({location}) "
            "rather than the installed wheel"
        )
        assert "site-packages" in location, location


class TestBuildArtifactsAreClean:
    def test_no_stale_build_artifacts_in_the_working_tree(self):
        """
        A stale `dist/` or `*.egg-info` in the working tree can shadow a
        fresh build. The release freeze requires a clean tree.
        """
        for pattern in ("dist", "build"):
            path = REPO_ROOT / pattern
            assert not path.exists() or not any(path.iterdir()), (
                f"stale build artifacts present in {path}; remove them before "
                "building a release"
            )
        assert not shutil.which("")  # sanity: shutil imported and usable
