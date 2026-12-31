"""Logs: one line per request and one per answer, tied together by the request's id."""

from app.observability.logs import new_request_id, setup_logging

__all__ = ["new_request_id", "setup_logging"]
