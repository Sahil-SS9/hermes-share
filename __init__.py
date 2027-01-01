"""Directory-plugin entry point for hermes-share.

Hermes mounts this file as ``hermes_plugins.<slug>`` with the repository root on the module's
search path, so the sibling package is imported relatively: the plugin's own copy, never an
installed one. pytest must not import this file on its own (tests/conftest.py).
"""

from __future__ import annotations

from .hermes_share.plugin import plugin

__all__ = ["plugin"]
