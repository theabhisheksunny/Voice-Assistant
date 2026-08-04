"""Logging setup."""
import logging
import os
from logging.handlers import RotatingFileHandler

def setup_logging():
    from src.config.settings import PERSIST_DIR
    log_dir = os.path.join(PERSIST_DIR, "logs")
    os.makedirs(log_dir, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            RotatingFileHandler(
                os.path.join(log_dir, "assistant.log"),
                maxBytes=2_000_000,
                backupCount=5,
                encoding="utf-8",
            ),
            logging.StreamHandler(),
        ],
    )
