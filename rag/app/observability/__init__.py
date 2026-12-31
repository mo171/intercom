"""Logs: one line per request and one per answer, tied together by the request's id."""

from app.observability.logs import setup_logging

__all__ = ["setup_logging"]
