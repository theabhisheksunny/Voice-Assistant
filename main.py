"""
Voice Assistant - Entry Point.
Runs in the system tray and stays active until the user exits.
"""
import ctypes
import logging
import os
import sys
import traceback

DEBUG = os.environ.get("BABY_DEBUG") == "1"
if getattr(sys, 'frozen', False):
    BASE = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "BabyVoiceAssistant")
else:
    BASE = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(BASE, "logs")
EARLY_LOG = os.path.join(LOG_DIR, "startup_error.log")
MUTEX_NAME = "Local\\BabyVoiceAssistantSingleInstance"
ERROR_ALREADY_EXISTS = 183


def _early_log(message):
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(EARLY_LOG, "a", encoding="utf-8") as f:
        f.write(message + "\n")


if sys.platform == "win32":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # PROCESS_SYSTEM_DPI_AWARE
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

    if not DEBUG:
        try:
            ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 0)
        except Exception:
            pass


def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except Exception:
        return False


def elevate(require_admin=False):
    if require_admin and not DEBUG and not is_admin():
        script = os.path.abspath(sys.argv[0])
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, f'"{script}"', None, 0)
        sys.exit(0)


def acquire_single_instance():
    if sys.platform != "win32":
        return None
    handle = ctypes.windll.kernel32.CreateMutexW(None, True, MUTEX_NAME)
    if not handle:
        return None
    if ctypes.windll.kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        _early_log("Another Baby Voice Assistant instance is already running.")
        if DEBUG:
            print("Baby is already running. Exit the tray icon before starting another copy.")
        else:
            try:
                ctypes.windll.user32.MessageBoxW(None, "Baby is already running.", "Voice Assistant", 0x40)
            except Exception:
                pass
        sys.exit(0)
    return handle


def main():
    mutex = None
    try:
        sys.path.insert(0, BASE)
        from src.config.settings import REQUIRE_ADMIN

        require_admin = REQUIRE_ADMIN or os.environ.get("BABY_REQUIRE_ADMIN") == "1"
        elevate(require_admin=require_admin)
        mutex = acquire_single_instance()

        from src.telemetry.tracing.logger import setup_logging
        setup_logging()
        logging.getLogger(__name__).info("Voice Assistant starting...")

        from src.voice.audio.assistant import Assistant
        from src.ui.tray.tray import TrayApp

        TrayApp(Assistant()).run()
    except Exception:
        err = traceback.format_exc()
        _early_log(err)
        try:
            logging.getLogger(__name__).exception("Fatal startup error.")
        except Exception:
            pass
        if DEBUG:
            raise
    finally:
        if mutex:
            ctypes.windll.kernel32.ReleaseMutex(mutex)
            ctypes.windll.kernel32.CloseHandle(mutex)


if __name__ == "__main__":
    main()
