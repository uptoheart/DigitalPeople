"""运行日志：把异常与关键流程写入 ~/.xiaohei/logs/，方便排查闪退。"""

from __future__ import annotations

import faulthandler
import logging
import sys
import threading
import traceback
from logging.handlers import RotatingFileHandler

from PyQt6.QtCore import qInstallMessageHandler

from .config import APP_DIR

LOG_DIR = APP_DIR / "logs"
LOG_PATH = LOG_DIR / "xiaohei.log"
FAULT_PATH = LOG_DIR / "fault.log"

_fault_stream = None


def setup_logging() -> logging.Logger:
    """安装文件日志、异常钩子和 Qt 消息钩子，重复调用安全。"""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("xiaohei")
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    handler = RotatingFileHandler(
        str(LOG_PATH), maxBytes=2 * 1024 * 1024, backupCount=2, encoding="utf-8"
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s [%(threadName)s] %(levelname)s %(message)s")
    )
    logger.addHandler(handler)
    logger.propagate = False

    _install_exception_hooks(logger)
    _install_qt_handler(logger)
    _install_faulthandler()
    logger.info("================ 启动 ================")
    return logger


def _install_exception_hooks(logger: logging.Logger) -> None:
    def excepthook(exc_type, exc_value, exc_tb) -> None:
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        logger.error("未捕获异常（界面很可能随之退出）:\n%s", text)
        try:
            logging.shutdown()
        except Exception:
            pass

    sys.excepthook = excepthook

    def thread_hook(args) -> None:
        name = args.thread.name if args.thread is not None else "?"
        text = "".join(
            traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)
        )
        logger.error("线程 %s 异常:\n%s", name, text)

    threading.excepthook = thread_hook


def _install_qt_handler(logger: logging.Logger) -> None:
    def handler(mode, context, message) -> None:
        logger.warning("Qt[%s] %s", mode, message)

    qInstallMessageHandler(handler)


def _install_faulthandler() -> None:
    global _fault_stream
    try:
        _fault_stream = open(FAULT_PATH, "a", encoding="utf-8", buffering=1)
        faulthandler.enable(file=_fault_stream, all_threads=True)
    except Exception:
        _fault_stream = None
