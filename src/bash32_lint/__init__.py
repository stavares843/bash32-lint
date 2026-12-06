"""Find bash constructs that break on macOS's /bin/bash 3.2, and run scripts under a real bash 3.2."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("bash32-lint")
except PackageNotFoundError:
    __version__ = "0.0.0"
