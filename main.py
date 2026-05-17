"""
Voice Assistant - Entry Point
Runs silently in background. System tray only. Admin privileges.
"""
import sys, os, ctypes, logging

if sys.platform == "win32":
    try: ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 0)
    except: pass

def is_admin():
    try: return ctypes.windll.shell32.IsUserAnAdmin()
    except: return False

def elevate():
    if not is_admin():
        script = os.path.abspath(sys.argv[0])
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, f'"{script}"', None, 0)
        sys.exit(0)

def main():
    elevate()
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from src.utils.logger import setup_logging
    setup_logging()
    logging.getLogger(__name__).info("Voice Assistant starting...")
    from src.core.assistant import Assistant
    from src.gui.tray import TrayApp
    TrayApp(Assistant()).run()

if __name__ == "__main__":
    main()
