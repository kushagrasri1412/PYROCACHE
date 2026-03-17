"""Structured logging for PyroCache — replaces print() everywhere."""

from __future__ import annotations

import logging
import sys
from typing import Any


def setup_logger(name: str = "pyrocache", level: str = "INFO") -> logging.Logger:
    """Create a structured logger with consistent formatting."""
    logger = logging.getLogger(name)

    if logger.handlers:
        return logger

    logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(logging.DEBUG)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(name)-12s | %(message)s",
        datefmt="%H:%M:%S",
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.propagate = False

    return logger


# Pre-configured loggers for each subsystem
server_log = setup_logger("pyrocache.srv")
protocol_log = setup_logger("pyrocache.proto")
store_log = setup_logger("pyrocache.store")
expiry_log = setup_logger("pyrocache.expiry")
eviction_log = setup_logger("pyrocache.evict")
persistence_log = setup_logger("pyrocache.aof")
pubsub_log = setup_logger("pyrocache.pubsub")
auth_log = setup_logger("pyrocache.auth")
prefetch_log = setup_logger("pyrocache.ai")
webapp_log = setup_logger("pyrocache.web")
