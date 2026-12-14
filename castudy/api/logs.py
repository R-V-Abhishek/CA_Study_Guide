"""Access-log hygiene (D1 retro, exit 12): the sign-in callback's query carries the OAuth
`code` and `state`; they are one-time, but never belong in a log."""

import logging

REDACTED_PATHS = ("/api/auth/callback",)


class RedactCallbackQuery(logging.Filter):
    """Drop the query string of redacted paths from uvicorn's access-log records.

    uvicorn's access record args are (client, method, path with query, http version, status).
    """

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str):
            path, _, query = args[2].partition("?")
            if query and path in REDACTED_PATHS:
                record.args = (args[0], args[1], f"{path}?[redacted]", args[3], args[4])
        return True


def install_access_log_filter() -> None:
    logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, RedactCallbackQuery) for f in logger.filters):
        logger.addFilter(RedactCallbackQuery())
