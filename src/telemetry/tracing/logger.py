"""Logging setup."""
import logging
import os
from logging.handlers import RotatingFileHandler


def setup_logging():
    from src.config.settings import PERSIST_DIR
    log_dir = os.path.join(PERSIST_DIR, "logs")
    os.makedirs(log_dir, exist_ok=True)
    handlers = [logging.StreamHandler()]
    log_path = os.path.join(log_dir, "assistant.log")
    fallback_log_path = os.path.join(PERSIST_DIR, ".tmp", "assistant.log")
    active_log_path = None
    for candidate in [log_path, fallback_log_path]:
        try:
            os.makedirs(os.path.dirname(candidate), exist_ok=True)
            handlers.insert(
                0,
                RotatingFileHandler(
                    candidate,
                    maxBytes=2_000_000,
                    backupCount=5,
                    encoding="utf-8",
                ),
            )
            active_log_path = candidate
            break
        except OSError:
            continue

    try:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            handlers=handlers,
        )
        if active_log_path == fallback_log_path:
            logging.getLogger(__name__).warning("File logging unavailable at %s; using %s.", log_path, fallback_log_path)
        elif active_log_path is None:
            logging.getLogger(__name__).warning("File logging unavailable; continuing with console logging.")
    except Exception:
        logging.basicConfig(level=logging.INFO)
