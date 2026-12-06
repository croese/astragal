"""The library's version, read from the installed package's metadata.

pyproject.toml is the only place the version is written, so it can't drift: before
this, `__init__.py` had its own copy that a release could forget to bump. Records
store this version, so it matters that it's right.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("astragal")
except PackageNotFoundError:  # running from a source tree that was never installed
    __version__ = "0+unknown"
