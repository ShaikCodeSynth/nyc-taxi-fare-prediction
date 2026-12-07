"""Enterprise-style pipeline logger used by every stage.

Every stage writes one log file with this layout:

    ===== banner: platform name + pipeline title =====
    [EXECUTION METADATA]
    ===== STAGE NN/TT | TITLE =====
    2026-12-06 10:15:02.123 | INFO | Key                 : value
    ...
    ===== COMPLETED / status block / END OF EXECUTION =====
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

DEFAULT_PLATFORM = "NYC TAXI TRIP INTELLIGENCE PLATFORM"
LINE_WIDTH = 80
KEY_WIDTH = 20


class _MillisecondFormatter(logging.Formatter):
    """Format records as: YYYY-MM-DD HH:MM:SS.mmm | LEVEL | message"""

    def format(self, record: logging.LogRecord) -> str:
        ts = self.formatTime(record, "%Y-%m-%d %H:%M:%S")
        return f"{ts}.{int(record.msecs):03d} | {record.levelname} | {record.getMessage()}"


def get_logger(name: str, log_file: Path | str, level: str = "INFO") -> logging.Logger:
    """Create a logger that writes to the screen and to one log file per stage.

    Args:
        name: Logger name, e.g. "stage_00".
        log_file: Path of the log file (its folder is created if missing).
        level: Minimum level to record ("INFO", "WARNING", ...).

    Returns:
        A configured logging.Logger. The log file is overwritten on each run.
    """
    log_file = Path(log_file)
    log_file.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(name)
    logger.setLevel(level)
    close_logger(logger)           # close old handlers: no duplicate lines, no locked files
    logger.propagate = False       # do not also print through the root logger

    for handler in (logging.FileHandler(log_file, mode="w", encoding="utf-8"),
                    logging.StreamHandler(sys.stdout)):
        handler.setFormatter(_MillisecondFormatter())
        logger.addHandler(handler)
    return logger


def close_logger(logger: logging.Logger) -> None:
    """Flush and close all handlers so the log file is released (important on Windows)."""
    for handler in list(logger.handlers):
        handler.flush()
        handler.close()
        logger.removeHandler(handler)


def _raw(logger: logging.Logger, text: str = "") -> None:
    """Write a line with no timestamp or level (used for banners and rules)."""
    for handler in logger.handlers:
        handler.stream.write(text + "\n")
        handler.flush()


def banner(logger: logging.Logger, title: str, platform: str = DEFAULT_PLATFORM) -> None:
    """Top title block: platform name and pipeline title, centred between '=' rules."""
    _raw(logger, "=" * LINE_WIDTH)
    _raw(logger, platform.center(LINE_WIDTH))
    _raw(logger, title.upper().center(LINE_WIDTH))
    _raw(logger, "=" * LINE_WIDTH)


def section(logger: logging.Logger, name: str) -> None:
    """Section header such as [EXECUTION METADATA] over a '-' rule."""
    _raw(logger)
    _raw(logger, f"[{name.upper()}]")
    _raw(logger, "-" * LINE_WIDTH)


def stage(logger: logging.Logger, number: int, total: int, title: str) -> None:
    """Stage header: ' STAGE 01/03 | TITLE' between '=' rules."""
    _raw(logger)
    _raw(logger, "=" * LINE_WIDTH)
    _raw(logger, f" STAGE {number:02d}/{total:02d} | {title.upper()}")
    _raw(logger, "=" * LINE_WIDTH)


def log_kv(logger: logging.Logger, key: str, value: Any, level: int = logging.INFO) -> None:
    """Timestamped 'Key : value' line with the key padded to KEY_WIDTH characters."""
    logger.log(level, f"{key:<{KEY_WIDTH}}: {value}")


def plain_kv(logger: logging.Logger, key: str, value: Any) -> None:
    """'KEY : value' line without timestamp (used in the final status block)."""
    _raw(logger, f"{key:<{KEY_WIDTH}}: {value}")


def end_banner(logger: logging.Logger, status: dict[str, Any]) -> None:
    """Final block: COMPLETED banner, status lines, END OF EXECUTION banner."""
    _raw(logger)
    _raw(logger, "=" * LINE_WIDTH)
    _raw(logger, "COMPLETED".center(LINE_WIDTH))
    _raw(logger, "=" * LINE_WIDTH)
    for key, value in status.items():
        plain_kv(logger, key, value)
    _raw(logger, "=" * LINE_WIDTH)
    _raw(logger, "END OF EXECUTION".center(LINE_WIDTH))
    _raw(logger, "=" * LINE_WIDTH)
