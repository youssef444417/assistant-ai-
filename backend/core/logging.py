"""
Logging configuration for the application.

A single setup function keeps log format consistent across modules
and makes it easy to adjust verbosity via the DEBUG setting later.
"""

import logging
import sys


def setup_logging(*, debug: bool = False) -> None:
    """
    Configure the root logger once at application startup.

    Args:
        debug: When True, set log level to DEBUG; otherwise INFO.
    """
    level = logging.DEBUG if debug else logging.INFO

    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
        force=True,
    )
