"""Automation handler - windows, typing, shortcuts, files, media."""
import os, time, pyautogui

HOME = os.path.expanduser("~")


class AutoHandler:
    def __init__(self, speech):
        self.s = speech

    # Windows
    def minimize(self): pyautogui.hotkey("win","down"); self.s.speak("Minimized.")
    def maximize(self): pyautogui.hotkey("win","up"); self.s.speak("Maximized.")
    def close_win(self): pyautogui.hotkey("alt","F4"); self.s.speak("Closed.")
    def switch_win(self): pyautogui.hotkey("alt","tab")
    def desktop(self): pyautogui.hotkey("win","d"); self.s.speak("Showing desktop.")
    def min_all(self): pyautogui.hotkey("win","m"); self.s.speak("All minimized.")
    def snap_left(self): pyautogui.hotkey("win","left"); self.s.speak("Snapped left.")
    def snap_right(self): pyautogui.hotkey("win","right"); self.s.speak("Snapped right.")
    def fullscreen(self): pyautogui.press("f11"); self.s.speak("Done.")

    # Media
    def media_toggle(self): pyautogui.press("playpause"); self.s.speak("Toggled.")
    def media_next(self): pyautogui.press("nexttrack"); self.s.speak("Playing next track.")
    def media_prev(self): pyautogui.press("prevtrack"); self.s.speak("Playing previous track.")

    # Typing
    def type_text(self, cmd):
        txt = cmd.replace("type ","",1).strip()
        if txt:
            time.sleep(0.5)
            try:
                import pyperclip
                old = pyperclip.paste()
                pyperclip.copy(txt)
                pyautogui.hotkey("ctrl","v")
                time.sleep(0.1)  # Brief sleep to allow OS to paste before restoring
                pyperclip.copy(old)
            except Exception:
                pyautogui.typewrite(txt, interval=0.02)
            self.s.speak("Typed.")

    def enter(self): pyautogui.press("enter")
    def escape(self): pyautogui.press("escape")

    def shortcut(self, cmd):
        SC = {
            "copy":["ctrl","c"],"paste":["ctrl","v"],"cut":["ctrl","x"],
            "undo":["ctrl","z"],"redo":["ctrl","y"],"save":["ctrl","s"],
            "select all":["ctrl","a"],"find":["ctrl","f"],
            "new tab":["ctrl","t"],"close tab":["ctrl","w"],
            "refresh":["f5"],"task manager":["ctrl","shift","escape"],
            "emoji":["win","."],"print":["ctrl","p"],
            "zoom in":["ctrl","="],"zoom out":["ctrl","-"],
            "bold":["ctrl","b"],"italic":["ctrl","i"],
            "screenshot":["win","shift","s"],"clipboard history":["win","v"],
            "incognito":["ctrl","shift","n"],"address bar":["ctrl","l"],
        }
        for name, keys in SC.items():
            if name in cmd:
                pyautogui.hotkey(*keys); self.s.speak("Done."); return
        self.s.speak("Sorry, I don't know that shortcut.")

    # Clipboard
    def copy(self): pyautogui.hotkey("ctrl","c"); self.s.speak("Copied to clipboard.")
    def paste(self): pyautogui.hotkey("ctrl","v"); self.s.speak("Pasted.")

    # Folders
    def open_folder(self, name):
        p = os.path.join(HOME, name)
        if os.path.exists(p): os.startfile(p); self.s.speak(f"Opening {name}.")

    def open_folder_cmd(self, cmd):
        f = cmd.replace("open folder","").replace("open directory","").strip()
        if not f: os.startfile(HOME); self.s.speak("Opening home folder."); return
        for p in [os.path.join(HOME,f), os.path.join(HOME,"Desktop",f), os.path.join(HOME,"Documents",f), f]:
            if os.path.exists(p): os.startfile(p); self.s.speak(f"Opening {f}."); return
        self.s.speak(f"Sorry, I couldn't find the folder {f}.")

