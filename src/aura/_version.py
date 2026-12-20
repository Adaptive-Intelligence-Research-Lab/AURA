"""
Canonical package version — AURA single-source-of-truth.

This module is the ONLY place in the repository where the project version is
declared. Every other version surface is derived from it:

- ``aura.__version__`` re-exports ``__version__`` from this module.
- ``RuntimeConfig().version`` and ``SessionMetadata.runtime_version`` default
  to it.
- The ``core.system_info`` capability reports it as ``runtime_version``.
- The build backend reads it at BUILD time (see ``[tool.hatch.version]`` in
  ``pyproject.toml``) to stamp the wheel and sdist metadata.

Rationale
---------
Declaring the version here rather than in ``pyproject.toml`` makes the
canonical value a plain Python literal that is importable at runtime with no
parsing, no file I/O and no dependency on the build backend. Hatchling's
``[tool.hatch.version] path`` mechanism reads the same literal during the
build, so the distribution metadata and the runtime value cannot drift apart.

The previous arrangement allowed the two to drift: ``pyproject.toml`` declared
``0.2.0`` while this package reported ``0.1.0`` (finding F-14). Keeping the
literal in exactly one file removes the possibility of drift by construction.

Bump procedure: change the literal below, then rebuild. There is no second
declaration to update.
"""

__version__ = "0.2.1"

__all__ = ["__version__"]
