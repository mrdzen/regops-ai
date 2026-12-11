"""One logging configuration for the long-running processes (SPEC-011): the API (`regops serve` hands it to uvicorn)
and the worker (Celery's `setup_logging` signal applies it). Records go to stderr as `time level logger: message`.

Command output of the batch tools stays `print`: it is the command's result, not a log."""

from __future__ import annotations

import logging.config
from typing import Any

FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def config(level: str = "INFO") -> dict[str, Any]:
    """The `dictConfig` for `level` (the root logger's level; uvicorn's loggers share the handler)."""
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"plain": {"format": FORMAT}},
        "handlers": {"stderr": {"class": "logging.StreamHandler", "formatter": "plain", "stream": "ext://sys.stderr"}},
        "root": {"handlers": ["stderr"], "level": level},
        "loggers": {
            # uvicorn's own loggers propagate to the root handler instead of keeping their handlers.
            "uvicorn": {"handlers": [], "propagate": True},
            "uvicorn.error": {"handlers": [], "propagate": True},
            "uvicorn.access": {"handlers": [], "propagate": True},
            "httpx": {"level": "WARNING"},
            "httpcore": {"level": "WARNING"},
        },
    }


LOGGING = config()


def configure(level: str | int = "INFO") -> None:
    name = level if isinstance(level, str) else logging.getLevelName(level)
    logging.config.dictConfig(config(name.upper()))
