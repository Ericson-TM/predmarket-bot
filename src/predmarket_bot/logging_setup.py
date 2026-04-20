import logging
import sys
from typing import Any

import structlog

SENSITIVE_KEYS = frozenset(
    {
        "api_key",
        "apikey",
        "api-key",
        "authorization",
        "auth",
        "private_key",
        "privatekey",
        "private-key",
        "token",
        "access_token",
        "refresh_token",
        "password",
        "secret",
        "x-api-key",
        "client_secret",
        "session",
        "cookie",
    }
)


def strip_secrets_processor(
    logger: Any, method_name: str | None, event_dict: dict[str, Any]
) -> dict[str, Any]:
    # Note: only top-level event_dict keys are scanned. Nested dicts (e.g., raw
    # header objects) are not traversed — callers must not pass raw header dicts
    # to log calls; log typed fields explicitly instead.
    for key in list(event_dict.keys()):
        if key.lower() in SENSITIVE_KEYS:
            event_dict[key] = "[REDACTED]"
    return event_dict


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, level.upper()),
    )
    logging.root.setLevel(getattr(logging, level.upper()))

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            strip_secrets_processor,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(getattr(logging, level.upper())),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
