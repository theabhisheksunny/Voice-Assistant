"""Build standalone .exe"""
import PyInstaller.__main__
import os
import shutil
BASE = os.path.dirname(os.path.abspath(__file__))
ICON = os.path.join(BASE, "src", "assets", "icon.ico")
if not os.path.exists(ICON):
    from src.assets.create_icon import create_logo
    create_logo()
PyInstaller.__main__.run([
    "main.py", "--onefile", "--noconsole", "--name=VoiceAssistant",
    f"--icon={ICON}", "--add-data=src;src", "--uac-admin",
    "--hidden-import=pyttsx3.drivers", "--hidden-import=pyttsx3.drivers.sapi5",
    "--hidden-import=comtypes", "--hidden-import=pycaw", "--hidden-import=pystray",
    "--hidden-import=PIL", "--collect-all=pyttsx3", "--collect-all=comtypes",
])
for f in ["build", "VoiceAssistant.spec"]:
    p = os.path.join(BASE, f)
    if os.path.exists(p): shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
print("Done! -> dist/VoiceAssistant.exe")
