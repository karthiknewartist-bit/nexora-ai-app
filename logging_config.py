"""NEXORA CORE: Logging Configuration Module (Python 3.10+ / Cloud Ready).

Sets up structured console and optional rotating file logging for NEXORA CORE
without crashing if disk permissions or paths are restricted on cloud hosts.
"""
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
from typing import Optional

_CONFIGURED = False


def _resolve_log_dir() -> Optional[Path]:
    """Resolve the log directory from config if available, else fallback."""
    try:
        import config  # type: ignore

        log_dir = getattr(config, "LOG_DIR", None)
        if log_dir is not None:
            return Path(log_dir)
    except Exception:
        pass

    env_dir = os.getenv("NEXORA_LOG_DIR")
    if env_dir:
        return Path(env_dir)

    return Path(__file__).resolve().parent / "logs"


def setup_logging(level: Optional[str] = None) -> logging.Logger:
    """Configure root and nexora loggers once per process."""
    global _CONFIGURED

    root_logger = logging.getLogger()
    app_logger = logging.getLogger("nexora")

    level_name = (level or os.getenv("NEXORA_LOG_LEVEL") or "INFO").upper().strip()
    numeric_level = getattr(logging, level_name, logging.INFO)

    if _CONFIGURED:
        app_logger.setLevel(numeric_level)
        return app_logger

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    root_logger.setLevel(numeric_level)
    app_logger.setLevel(numeric_level)

    # Console handler (captured by Streamlit Cloud logs)
    has_stream = any(isinstance(h, logging.StreamHandler) and not isinstance(h, RotatingFileHandler) for h in root_logger.handlers)
    if not has_stream:
        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(numeric_level)
        stream_handler.setFormatter(formatter)
        root_logger.addHandler(stream_handler)

    # Optional rotating file handler with safe fallback
    log_dir = _resolve_log_dir()
    if log_dir is not None:
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
            log_file = log_dir / "nexora.log"
            has_file = any(
                isinstance(h, RotatingFileHandler) and Path(h.baseFilename) == log_file
                for h in root_logger.handlers
            )
            if not has_file:
                file_handler = RotatingFileHandler(
                    log_file,
                    maxBytes=2 * 1024 * 1024,
                    backupCount=3,
                    encoding="utf-8",
                )
                file_handler.setLevel(numeric_level)
                file_handler.setFormatter(formatter)
                root_logger.addHandler(file_handler)
        except OSError:
            app_logger.warning("Could not initialize file logging at %s; using console only.", log_dir)

    _CONFIGURED = True
    return app_logger
