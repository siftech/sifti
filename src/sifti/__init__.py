"""sifti: SIFT interfaces.

General, domain-free building blocks for Dash apps: panels and layouts,
Mantine controls (nuggets, chat), charts with significance marks, themes,
and per-user translations. Domain libraries build on it;
sifti never depends on them.
"""

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _installed_version

try:  # the version in pyproject.toml, from the installed package's metadata
    __version__ = _installed_version("sifti")
except PackageNotFoundError:  # running from a source tree that isn't installed
    # No "+": Dash builds asset URLs from the version, and "+" breaks them.
    __version__ = "0.0.0.dev0"

# Served by Dash to apps importing sifti.dash: the stylesheet, and the script
# for chat histories (autoscroll) and chat inputs (Ctrl+Enter).
_css_dist = [{"relative_package_path": "sifti.css", "namespace": "sifti"}]
_js_dist = [{"relative_package_path": "sifti.js", "namespace": "sifti"}]

# sifti's own callbacks (chat attachments, sheets) for an app made without
# mount_dash, which installs them itself: sifti.install(app).
from .callbacks import install  # noqa: E402

__all__ = ["__version__", "install"]
