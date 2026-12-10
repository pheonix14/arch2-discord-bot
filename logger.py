import logging
import os
from logging.handlers import RotatingFileHandler

RED = "\033[31m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
BLUE = "\033[34m"
RESET = "\033[0m"

FAIL_KEYWORDS = ("fail", "failed", "not found", "missing", "error", "denied")
COMPLETE_KEYWORDS = (
    "completed",
    "complete",
    "connected",
    "synced",
    "loaded",
    "attached",
    "awarded",
    "stopped",
    "ready",
    "initialized",
    "success",
)
PROCESS_KEYWORDS = (
    "starting",
    "loading",
    "processing",
    "connecting",
    "discovering",
    "syncing",
    "running",
    "checking",
)


class ColorFormatter(logging.Formatter):
    """ANSI console formatter: red for fails/not found, blue for process, green for completed."""

    def format(self, record: logging.LogRecord) -> str:
        rendered = super().format(record)
        if os.environ.get("NO_COLOR"):
            return rendered

        msg_lower = record.getMessage().lower()
        color = BLUE

        if record.levelno >= logging.ERROR or any(k in msg_lower for k in FAIL_KEYWORDS):
            color = RED
        elif record.levelno == logging.WARNING:
            color = YELLOW
        elif any(k in msg_lower for k in COMPLETE_KEYWORDS):
            color = GREEN
        elif any(k in msg_lower for k in PROCESS_KEYWORDS):
            color = BLUE

        return f"{color}{rendered}{RESET}"


def setup_logger(
    name: str = "archy",
    log_dir: str = "logs",
    log_file: str = "archy.log",
    level: str = "INFO",
    max_bytes: int = 5 * 1024 * 1024,
    backup_count: int = 3,
) -> logging.Logger:
    """Configure and return a logger with colored console and plain rotating file handlers."""
    os.makedirs(log_dir, exist_ok=True)
    logger = logging.getLogger(name)

    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(numeric_level)

    if logger.handlers:
        return logger

    fmt = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"

    console_handler = logging.StreamHandler()
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(ColorFormatter(fmt=fmt, datefmt=datefmt))

    file_path = os.path.join(log_dir, log_file)
    file_handler = RotatingFileHandler(
        file_path, maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8"
    )
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(logging.Formatter(fmt=fmt, datefmt=datefmt))

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)

    return logger
