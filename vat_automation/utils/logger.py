"""Logging configuration for VAT automation."""

import logging
import sys

from rich.console import Console
from rich.logging import RichHandler


def setup_logger(name: str = "vat_automation", verbose: bool = False) -> logging.Logger:
    """Set up and return a logger with rich formatting.

    Args:
        name: Logger name.
        verbose: If True, set level to DEBUG; otherwise INFO.

    Returns:
        Configured logger instance.
    """
    level = logging.DEBUG if verbose else logging.INFO

    logging.basicConfig(
        level=level,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[
            RichHandler(
                console=Console(stderr=True),
                show_time=True,
                show_path=verbose,
                rich_tracebacks=True,
            )
        ],
    )

    logger = logging.getLogger(name)
    logger.setLevel(level)

    return logger


def get_logger(name: str = "vat_automation") -> logging.Logger:
    """Get an existing logger by name.

    Args:
        name: Logger name.

    Returns:
        Logger instance.
    """
    return logging.getLogger(name)
