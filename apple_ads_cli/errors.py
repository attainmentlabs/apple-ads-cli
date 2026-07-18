"""CLI error types."""

from __future__ import annotations

from typing import Any


class CliError(Exception):
    """Expected CLI failure with a stable machine-readable code."""

    def __init__(self, message: str, code: str = "error", exit_code: int = 1, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.exit_code = exit_code
        self.details = details
