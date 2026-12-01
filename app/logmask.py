"""Keep the MCP capability path out of logs.

The capability path is a credential: on the MCP mount it is what authorizes a call that
carries no Authorization header. Both the gateway's request logger and uvicorn's access
log write request paths, so a filter on each logger replaces the path with a placeholder.

Any other value shaped like a generated capability path (`mcp-` plus 16 or more hex digits) is masked too,
under its own placeholder, so an old path still sent by a stale client, or a guess, never reaches a log in
plain text and can still be told apart from the current path.
"""
import logging
import re

MASK = "<capability-path>"
OTHER_MASK = "<other-capability-path>"
MIN_SECRET_LEN = 16  # short values such as the default "mcp" are not secrets; masking them would mangle logs
PATH_PATTERN = re.compile(r"mcp-[0-9a-fA-F]{16,}")


def mask_secret(value, secret: str):
    if not isinstance(value, str):
        return value
    if secret and len(secret) >= MIN_SECRET_LEN:
        value = value.replace(secret, MASK)
    return PATH_PATTERN.sub(OTHER_MASK, value)


def strip_query(value):
    """'/oauth/authorize?a=1&b=2' -> '/oauth/authorize?<2 params>'; other values unchanged."""
    if not isinstance(value, str) or not value.startswith("/") or "?" not in value:
        return value
    path, query = value.split("?", 1)
    return f"{path}?<{len([p for p in query.split('&') if p])} params>"


class CapabilityPathFilter(logging.Filter):
    """Rewrites a log record's message and string arguments so the capability path never reaches a handler."""

    def __init__(self, secret: str):
        super().__init__()
        self.secret = secret

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = mask_secret(record.msg, self.secret)
        if isinstance(record.args, tuple):
            record.args = tuple(mask_secret(a, self.secret) for a in record.args)
            if record.name == "uvicorn.access":
                # Query strings can carry OAuth state, PKCE challenges or codes: keep only the parameter count
                record.args = tuple(strip_query(a) for a in record.args)
        elif isinstance(record.args, dict):
            record.args = {k: mask_secret(v, self.secret) for k, v in record.args.items()}
        return True


def install(secret: str, logger_names=("uvicorn.access", "uvicorn.error", "gemini-proxmox")) -> None:
    """Attach the filter to the loggers that write request paths. Call after uvicorn has configured logging."""
    path_filter = CapabilityPathFilter(secret)
    for name in logger_names:
        logging.getLogger(name).addFilter(path_filter)
