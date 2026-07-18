"""Redaction helpers for safe CLI output."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any


def display_path(value: str | Path | None) -> str | None:
    """Render paths without exposing a local account name."""

    if not value:
        return None
    text = str(value)
    home = str(Path.home())
    if text == home:
        return "~"
    if text.startswith(home + os.sep):
        return "~/" + text[len(home) + 1 :]
    mac_home_prefix = os.sep + "Users" + os.sep
    if text.startswith(mac_home_prefix):
        pieces = text.split(os.sep)
        if len(pieces) > 3:
            return "~/" + "/".join(pieces[3:])
    return text


def mask_identifier(value: Any) -> str | None:
    """Mask an account or resource ID while preserving the last four chars."""

    if value is None:
        return None
    text = str(value)
    if not text:
        return None
    if len(text) <= 4:
        return "*" * len(text)
    return ("*" * (len(text) - 4)) + text[-4:]


def profile_display(profile: dict[str, Any], *, reveal: bool = False) -> dict[str, Any]:
    """Return safe profile fields for doctor and profile-list output."""

    return {
        "org_id": str(profile.get("org_id")) if reveal else mask_identifier(profile.get("org_id")),
        "env_file": display_path(profile.get("env_file")),
        "adam_id": str(profile.get("adam_id")) if reveal else mask_identifier(profile.get("adam_id")),
    }
