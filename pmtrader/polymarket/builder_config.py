"""Optional Polymarket V2 Builder Program attribution config."""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Mapping

logger = logging.getLogger(__name__)

_BUILDER_CODE_RE = re.compile(r"^(?:0[xX])?([0-9a-fA-F]{64})$")
_BUILDER_ENV_VARS = ("PM_BUILDER_CODE", "POLYMARKET_BUILDER_CODE", "POLY_BUILDER_CODE")


def normalize_builder_code(raw: str) -> str | None:
    """Validate and normalize an optional 32-byte hex builder code."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return None
    match = _BUILDER_CODE_RE.match(cleaned)
    if not match:
        logger.warning(
            "Ignoring invalid builder code (expected 32-byte hex string)"
        )
        return None
    hex_body = match.group(1).lower()
    if hex_body == "0" * 64:
        logger.warning("Ignoring all-zero builder code")
        return None
    return f"0x{hex_body}"


def resolve_optional_builder_config(env: Mapping[str, str] | None = None):
    """Return BuilderConfig when a valid builder code env var is set, else None."""
    source = os.environ if env is None else env
    raw = ""
    for var in _BUILDER_ENV_VARS:
        val = (source.get(var) or "").strip()
        if val:
            raw = val
            break
    if not raw:
        return None
    code = normalize_builder_code(raw)
    if code is None:
        return None
    try:
        from py_clob_client_v2.clob_types import BuilderConfig
    except ImportError:
        try:
            from py_clob_client_v2 import BuilderConfig
        except ImportError:
            logger.warning(
                "py_clob_client_v2.BuilderConfig unavailable; omitting builder_config"
            )
            return None
    return BuilderConfig(builder_code=code)
