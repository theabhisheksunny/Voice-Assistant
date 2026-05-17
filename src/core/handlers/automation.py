"""Automation handler - windows, typing, shortcuts, files, media."""
import os, time, pyautogui
from src.utils.vocab import addr

HOME = os.path.expanduser("~")


class AutoHandler:
    def __init__(self, speech):
        self.s = speech

    # Windows
    def minimize(self): pyautogui.hotkey("win","down"); self.s.speak(f"Minimized, {addr()}.")
    def maximize(self): pyautogui.hotkey("win","up"); self.s.speak(f"Maximized, {addr()}.")
    def close_win(self): pyautogui.hotkey("alt","F4"); self.s.speak(f"Closed, {addr()}.")
    def switch_win(self): pyautogui.hotkey("alt","tab")
    def desktop(self): pyautogui.hotkey("win","d"); self.s.speak(f"Desktop, {addr()}.")
    def min_all(self): pyautogui.hotkey("win","m"); self.s.speak(f"All minimized, {addr()}.")
    def snap_left(self): pyautogui.hotkey("win","left"); self.s.speak(f"Snapped left, {addr()}.")
    def snap_right(self): pyautogui.hotkey("win","right"); self.s.speak(f"Snapped right, {addr()}.")
    def fullscreen(self): pyautogui.press("f11"); self.s.speak(f"Fullscreen, {addr()}.")

    # Media
    def media_toggle(self): pyautogui.press("playpause"); self.s.speak(f"Toggled, {addr()}.")
    def media_next(self): pyautogui.press("nexttrack"); self.s.speak(f"Next, {addr()}.")
    def media_prev(self): pyautogui.press("prevtrack"); self.s.speak(f"Previous, {addr()}.")

    # Typing
    def type_text(self, cmd):
        txt = cmd.replace("type ","",1).strip()
        if txt:
            time.sleep(0.5)
            try: import pyperclip; pyperclip.copy(txt); pyautogui.hotkey("ctrl","v")
            except: pyautogui.typewrite(txt, interval=0.02)
            self.s.speak(f"Typed, {addr()}.")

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
                pyautogui.hotkey(*keys); self.s.speak(f"Done, {addr()}."); return
        self.s.speak(f"Don't know that one, {addr()}.")

    # Clipboard
    def copy(self): pyautogui.hotkey("ctrl","c"); self.s.speak(f"Copied, {addr()}.")
    def paste(self): pyautogui.hotkey("ctrl","v"); self.s.speak(f"Pasted, {addr()}.")

    # Folders
    def open_folder(self, name):
        p = os.path.join(HOME, name)
        if os.path.exists(p): os.startfile(p); self.s.speak(f"Opening {name}, {addr()}.")

    def open_folder_cmd(self, cmd):
        f = cmd.replace("open folder","").replace("open directory","").strip()
        if not f: os.startfile(HOME); self.s.speak(f"Home folder, {addr()}."); return
        for p in [os.path.join(HOME,f), os.path.join(HOME,"Desktop",f), os.path.join(HOME,"Documents",f), f]:
            if os.path.exists(p): os.startfile(p); self.s.speak(f"Opening {f}, {addr()}."); return
        self.s.speak(f"Can't find {f}, {addr()}.")
