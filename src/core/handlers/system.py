"""System handler - power, volume, brightness, network, info."""
import os, ctypes, datetime, logging, re, time
import pyautogui, psutil, requests
from ctypes import cast, POINTER
from comtypes import CLSCTX_ALL
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
from urllib.parse import quote
from src.utils.vocab import addr

logger = logging.getLogger(__name__)
HOME = os.path.expanduser("~")


class SystemHandler:
    def __init__(self, speech):
        self.s = speech

    # Power
    def shutdown(self): self.s.speak(f"Shutting down in 10s, {addr()}!"); os.system("shutdown /s /t 10")
    def restart(self): self.s.speak(f"Restarting in 10s, {addr()}."); os.system("shutdown /r /t 10")
    def cancel_shutdown(self): os.system("shutdown /a"); self.s.speak(f"Cancelled, {addr()}.")
    def lock(self): self.s.speak(f"Locking, {addr()}."); ctypes.windll.user32.LockWorkStation()
    def sleep(self): self.s.speak(f"Sleep mode, {addr()}."); os.system("rundll32.exe powrprof.dll,SetSuspendState 0,1,0")
    def hibernate(self): self.s.speak(f"Hibernating, {addr()}."); os.system("shutdown /h")
    def logoff(self): self.s.speak(f"Logging off, {addr()}."); os.system("shutdown /l")

    def confirm_action(self, name, func):
        self.s.speak(f"Sure about {name}, {addr()}? Say yes.")
        r = self.s.listen_active()
        if r and any(w in r for w in ["yes","yeah","do it","sure","haan"]): func()
        else: self.s.speak(f"Cancelled, {addr()}.")

    # Volume
    def _vol(self):
        d = AudioUtilities.GetSpeakers()
        i = d.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return cast(i, POINTER(IAudioEndpointVolume))

    def toggle_mute(self):
        try:
            v = self._vol(); c = v.GetMute(); v.SetMute(not c, None)
            self.s.speak(f"{'Unmuted' if c else 'Muted'}, {addr()}.")
        except: pyautogui.press("volumemute"); self.s.speak(f"Toggled mute, {addr()}.")

    def vol_up(self): pyautogui.press("volumeup", presses=5); self.s.speak(f"Volume up, {addr()}.")
    def vol_down(self): pyautogui.press("volumedown", presses=5); self.s.speak(f"Volume down, {addr()}.")
    def vol_max(self):
        try: self._vol().SetMasterVolumeLevelScalar(1.0, None)
        except: pyautogui.press("volumeup", presses=50)
        self.s.speak(f"Max volume, {addr()}.")

    # Brightness
    def bright_up(self): self._brightness(20)
    def bright_down(self): self._brightness(-20)
    def _brightness(self, delta):
        try:
            import wmi; c = wmi.WMI(namespace="wmi")
            cur = c.WmiMonitorBrightness()[0].CurrentBrightness
            c.WmiMonitorBrightnessMethods()[0].WmiSetBrightness(max(0, min(100, cur+delta)), 0)
            self.s.speak(f"Brightness adjusted, {addr()}.")
        except: self.s.speak(f"Can't adjust brightness, {addr()}.")

    # Network
    def wifi_on(self): os.system('netsh interface set interface "Wi-Fi" enable'); self.s.speak(f"WiFi on, {addr()}.")
    def wifi_off(self): os.system('netsh interface set interface "Wi-Fi" disable'); self.s.speak(f"WiFi off, {addr()}.")
    def bluetooth(self): os.system("start ms-settings:bluetooth"); self.s.speak(f"Bluetooth settings, {addr()}.")

    # Info
    def battery(self):
        b = psutil.sensors_battery()
        if b: self.s.speak(f"Battery {b.percent}%, {'plugged in' if b.power_plugged else 'on battery'}, {addr()}.")
        else: self.s.speak(f"No battery detected, {addr()}.")

    def status(self):
        c = psutil.cpu_percent(interval=1); m = psutil.virtual_memory().percent
        self.s.speak(f"CPU {c}%, RAM {m}%, {addr()}.")

    def disk(self):
        d = psutil.disk_usage("C:\\")
        self.s.speak(f"C drive: {d.free//(1024**3)} GB free of {d.total//(1024**3)} GB, {addr()}.")

    def ip(self):
        try: self.s.speak(f"IP: {requests.get('https://api.ipify.org',timeout=5).text}, {addr()}.")
        except: self.s.speak(f"Can't fetch IP, {addr()}.")

    def uptime(self):
        d = int(time.time() - psutil.boot_time())
        self.s.speak(f"Uptime: {d//3600}h {(d%3600)//60}m, {addr()}.")

    # Weather
    def weather(self, cmd):
        city = self._weather_city(cmd)
        location = city or ""
        try:
            r = requests.get(f"https://wttr.in/{quote(location)}?format=j1", timeout=10)
            r.raise_for_status()
            data = r.json()
            current = data["current_condition"][0]
            area = data.get("nearest_area", [{}])[0]
            place = city.title() if city else self._weather_area_name(area)
            desc = current["weatherDesc"][0]["value"]
            temp = current.get("temp_C")
            feels = current.get("FeelsLikeC")
            humidity = current.get("humidity")
            wind = current.get("windspeedKmph")
            self.s.speak(
                f"Weather in {place}: {desc}, {temp} degrees Celsius, "
                f"feels like {feels}. Humidity {humidity} percent, wind {wind} kilometers per hour."
            )
        except Exception:
            logger.exception("Weather request failed.")
            self.s.speak(f"Weather unavailable, {addr()}.")

    def tell_time(self): self.s.speak(f"{datetime.datetime.now().strftime('%I:%M %p')}, {addr()}.")
    def tell_date(self): self.s.speak(f"{datetime.datetime.now().strftime('%A, %B %d, %Y')}, {addr()}.")
    def tell_day(self): self.s.speak(f"Today is {datetime.datetime.now().strftime('%A')}, {addr()}.")

    def _weather_city(self, cmd):
        text = cmd.lower()
        if any(p in text for p in ["current location", "my location", "near me", "here", "outside"]):
            return ""
        text = re.sub(r"\b(what is|what's|tell me|show me|check|current|today's|today|now|please|the)\b", " ", text)
        text = re.sub(r"\b(weather|temperature|temp|forecast|mausam|outside|like)\b", " ", text)
        text = re.sub(r"\b(in|at|for|of)\b", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    def _weather_area_name(self, area):
        name = self._nested_weather_value(area, "areaName") or "your current location"
        region = self._nested_weather_value(area, "region")
        country = self._nested_weather_value(area, "country")
        parts = [p for p in [name, region, country] if p]
        return ", ".join(parts)

    def _nested_weather_value(self, area, key):
        values = area.get(key) or []
        if values and isinstance(values[0], dict):
            return values[0].get("value")
        return None

    # Process
    def kill(self, cmd):
        n = cmd; 
        for w in ["kill","end task","force close"]: n = n.replace(w,"")
        n = n.strip()
        if n: os.system(f'taskkill /f /im {n}.exe 2>nul'); self.s.speak(f"Closed {n}, {addr()}.")

    def empty_bin(self):
        try: ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x07); self.s.speak(f"Bin emptied, {addr()}.")
        except: self.s.speak(f"Couldn't empty bin, {addr()}.")

    def screenshot(self):
        d = os.path.join(HOME, "Pictures", "Screenshots"); os.makedirs(d, exist_ok=True)
        p = os.path.join(d, f"ss_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
        pyautogui.screenshot().save(p)
        self.s.speak(f"Screenshot saved, {addr()}.")
