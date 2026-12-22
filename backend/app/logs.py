"""Keeps what customers type out of the logs.

uvicorn's access log writes each request's path with its query string, and the query string is what was typed:
addresses (`q`, `address`), often someone's home. The filter keeps the path and drops the query, so a line reads
`"GET /api/autocomplete HTTP/1.1" 200`. Address ids in `/api/address/{id}` stay: they're public register ids.
"""
import logging


class DropQueryStrings(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # uvicorn.access records: (client_addr, method, full_path, http_version, status_code)
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str) and "?" in args[2]:
            record.args = (*args[:2], args[2].split("?", 1)[0], *args[3:])
        return True


def install() -> None:
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, DropQueryStrings) for f in access.filters):
        access.addFilter(DropQueryStrings())
