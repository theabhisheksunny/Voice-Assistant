"""Logging setup."""
import logging, os

def setup_logging():
    from src.config.settings import PERSIST_DIR
    log_dir = os.path.join(PERSIST_DIR, "logs")
    os.makedirs(log_dir, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(os.path.join(log_dir, "assistant.log"), encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )
