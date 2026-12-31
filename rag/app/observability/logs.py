"""
Structured logs: one JSON object per line, tied together by the request's id.

    LOG_FORMAT=text   INFO  movinmind.api  POST /chat 200 4821ms        (your terminal)
    LOG_FORMAT=json   {"time": "...", "severity": "INFO", "message": "POST /chat 200",
                       "request_id": "a1b2c3d4e5f6", "status": 200, "ms": 4821}

JSON lets a log platform filter on fields ("every answer slower than 10 s"). Google Cloud
reads `severity` and `message` itself.

The API middleware sets request_id once per request, in a contextvar: every log line written
while that request runs gets it, in any module. Fields are added with `extra`:

    log.info("answer", extra={"route": "documents", "ms": 812})
"""

import contextvars
import json
import logging
import sys
import uuid
from datetime import UTC, datetime

# The request being served (set by the API middleware). "-" outside a request.
request_id: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
workspace: contextvars.ContextVar[str] = contextvars.ContextVar("workspace", default="-")

api = logging.getLogger("movinmind.api")

# Everything a LogRecord has anyway: not copied as an extra field.
STANDARD = set(vars(logging.LogRecord("", 0, "", 0, "", (), None))) | {
    "message", "asctime", "color_message"}  # color_message: uvicorn's, with terminal colours


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "severity": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id.get(),
            "workspace": workspace.get(),
        }
        data |= {k: v for k, v in vars(record).items()
                 if k not in STANDARD and not k.startswith("_")}
        if record.exc_info:
            data["exception"] = self.formatException(record.exc_info)
        return json.dumps(data, default=str, ensure_ascii=False)


class TextFormatter(logging.Formatter):
    """One readable line; the request id when there is one."""

    def format(self, record: logging.LogRecord) -> str:
        rid = request_id.get()
        line = f"{record.levelname:5}  {record.name}  " + (f"[{rid}] " if rid != "-" else "")
        line += record.getMessage()
        extras = {k: v for k, v in vars(record).items()
                  if k not in STANDARD and not k.startswith("_")}
        if extras:
            line += "  " + " ".join(f"{k}={v}" for k, v in extras.items())
        if record.exc_info:
            line += "\n" + self.formatException(record.exc_info)
        return line


def new_request_id() -> str:
    """The id of the request being served (set by the API middleware), or a new one."""
    rid = request_id.get()
    return rid if rid != "-" else uuid.uuid4().hex[:12]


def setup_logging(settings) -> None:
    """LOG_FORMAT and LOG_LEVEL → the root logger. Called once, at startup."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter()
                         if settings.log_format == "json" else TextFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(settings.log_level.upper())
    # one line per HTTP call
    for noisy in ("httpx", "httpx2", "httpcore", "google_genai", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    # uvicorn's own access log repeats our request line, without the ids: off
    logging.getLogger("uvicorn.access").handlers[:] = []
    logging.getLogger("uvicorn.access").propagate = False


def content(text: str, log_content: bool = False) -> dict:
    """What a log line may say about a question or an answer: its length, and the text only
    with LOG_CONTENT=true. Logs are copied, kept and read by many people."""
    return {"chars": len(text), **({"text": text} if log_content else {})}
