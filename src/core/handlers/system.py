"""System handler - power, volume, brightness, network, info."""
import os, ctypes, datetime, logging, re, time, subprocess, threading
import pyautogui, psutil, requests
from ctypes import cast, POINTER
from comtypes import CLSCTX_ALL
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
from urllib.parse import quote
from src.utils.vocab import addr

logger = logging.getLogger(__name__)
HOME = os.path.expanduser("~")

logger = logging.getLogger(__name__)
HOME = os.path.expanduser("~")


class SystemHandler:
    def __init__(self, speech):
        self.s = speech

    # Power
    def shutdown(self):
        self.s.speak("Shutting down the system in ten seconds.")
        sys_root = os.environ.get("SystemRoot", "C:\\windows")
        shutdown_path = os.path.join(sys_root, "system32", "shutdown.exe")
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        subprocess.Popen([shutdown_path, "/s", "/t", "10"], creationflags=flags)

    def restart(self):
        self.s.speak("Restarting the system in ten seconds.")
        sys_root = os.environ.get("SystemRoot", "C:\\windows")
        shutdown_path = os.path.join(sys_root, "system32", "shutdown.exe")
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        subprocess.Popen([shutdown_path, "/r", "/t", "10"], creationflags=flags)

    def cancel_shutdown(self):
        sys_root = os.environ.get("SystemRoot", "C:\\windows")
        shutdown_path = os.path.join(sys_root, "system32", "shutdown.exe")
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        subprocess.run([shutdown_path, "/a"], creationflags=flags)
        self.s.speak("Shutdown cancelled.")

    def lock(self):
        self.s.speak("Locking.")
        ctypes.windll.user32.LockWorkStation()

    def sleep(self):
        self.s.speak("Sleep mode.")
        try:
            ctypes.windll.powrprof.SetSuspendState(0, 1, 0)
        except Exception:
            flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            subprocess.run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], creationflags=flags)

    def hibernate(self):
        self.s.speak("Hibernating.")
        sys_root = os.environ.get("SystemRoot", "C:\\windows")
        shutdown_path = os.path.join(sys_root, "system32", "shutdown.exe")
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        subprocess.Popen([shutdown_path, "/h"], creationflags=flags)

    def logoff(self):
        self.s.speak("Logging off.")
        sys_root = os.environ.get("SystemRoot", "C:\\windows")
        shutdown_path = os.path.join(sys_root, "system32", "shutdown.exe")
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        subprocess.Popen([shutdown_path, "/l"], creationflags=flags)

    def confirm_action(self, name, func):
        if name == "shutdown":
            self.s.speak("Are you sure you want to shut down?")
        elif name == "restart":
            self.s.speak("Are you sure you want to restart?")
        else:
            self.s.speak(f"Are you sure you want to {name}?")
        r = self.s.listen_active()
        positive_words = ["yes", "yeah", "yep", "yup", "sure", "ok", "okay", "confirm", "go ahead", "do it", "haan"]
        if r and (any(w in r for w in positive_words) or name in r):
            func()
        else:
            self.s.speak("Cancelled.")

    # Volume
    def _vol(self):
        d = AudioUtilities.GetSpeakers()
        i = d.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return cast(i, POINTER(IAudioEndpointVolume))

    def toggle_mute(self):
        try:
            import pythoncom
            pythoncom.CoInitialize()
            v = self._vol()
            c = v.GetMute()
            v.SetMute(not c, None)
            self.s.speak(f"{'Unmuted' if c else 'Muted'}.")
        except Exception:
            pyautogui.press("volumemute")
            self.s.speak(f"Toggled mute.")

    def vol_up(self):
        try:
            import pythoncom
            pythoncom.CoInitialize()
            v = self._vol()
            cur = v.GetMasterVolumeLevelScalar()
            new_vol = min(1.0, cur + 0.1)
            v.SetMasterVolumeLevelScalar(new_vol, None)
            self.s.speak(f"Volume set to {int(new_vol * 100)} percent.")
        except Exception:
            pyautogui.press("volumeup", presses=5)
            self.s.speak(f"Volume up.")

    def vol_down(self):
        try:
            import pythoncom
            pythoncom.CoInitialize()
            v = self._vol()
            cur = v.GetMasterVolumeLevelScalar()
            new_vol = max(0.0, cur - 0.1)
            v.SetMasterVolumeLevelScalar(new_vol, None)
            self.s.speak(f"Volume set to {int(new_vol * 100)} percent.")
        except Exception:
            pyautogui.press("volumedown", presses=5)
            self.s.speak(f"Volume down.")

    def vol_max(self):
        try:
            import pythoncom
            pythoncom.CoInitialize()
            self._vol().SetMasterVolumeLevelScalar(1.0, None)
            self.s.speak(f"Max volume.")
        except Exception:
            pyautogui.press("volumeup", presses=50)
            self.s.speak(f"Max volume.")

    # Brightness
    def bright_up(self): self._brightness(20)
    def bright_down(self): self._brightness(-20)
    def _brightness(self, delta):
        try:
            import pythoncom
            pythoncom.CoInitialize()
            import wmi
            c = wmi.WMI(namespace="wmi")
            cur = c.WmiMonitorBrightness()[0].CurrentBrightness
            c.WmiMonitorBrightnessMethods()[0].WmiSetBrightness(max(0, min(100, cur+delta)), 0)
            self.s.speak(f"Brightness adjusted.")
        except Exception:
            self.s.speak(f"Can't adjust brightness.")

    # Network
    def _wifi_interface(self):
        try:
            flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            r = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True, timeout=5, creationflags=flags)
            for line in r.stdout.splitlines():
                if line.strip().startswith("Name"):
                    return line.split(":", 1)[1].strip()
        except Exception:
            pass
        return "Wi-Fi"

    def wifi_on(self):
        name = self._wifi_interface()
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        subprocess.run(["netsh", "interface", "set", "interface", name, "enable"], creationflags=flags)
        self.s.speak(f"WiFi on.")

    def wifi_off(self):
        name = self._wifi_interface()
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        subprocess.run(["netsh", "interface", "set", "interface", name, "disable"], creationflags=flags)
        self.s.speak(f"WiFi off.")

    def bluetooth(self):
        try:
            os.startfile("ms-settings:bluetooth")
            self.s.speak(f"Bluetooth settings.")
        except Exception:
            flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            subprocess.Popen("start ms-settings:bluetooth", shell=True, creationflags=flags)
            self.s.speak(f"Bluetooth settings.")

    # Info
    def battery(self):
        b = psutil.sensors_battery()
        if b: self.s.speak(f"Battery {b.percent}%, {'plugged in' if b.power_plugged else 'on battery'}.")
        else: self.s.speak(f"No battery detected.")

    def status(self):
        c = psutil.cpu_percent(interval=1); m = psutil.virtual_memory().percent
        self.s.speak(f"CPU {c}%, RAM {m}%.")

    def disk(self):
        d = psutil.disk_usage("C:\\")
        self.s.speak(f"C drive: {d.free//(1024**3)} GB free of {d.total//(1024**3)} GB.")

    def ip(self):
        try: self.s.speak(f"IP: {requests.get('https://api.ipify.org',timeout=5).text}.")
        except: self.s.speak(f"Can't fetch IP.")

    def uptime(self):
        d = int(time.time() - psutil.boot_time())
        self.s.speak(f"Uptime: {d//3600}h {(d%3600)//60}m.")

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
            self.s.speak(f"Weather unavailable.")

    def tell_time(self): self.s.speak(f"{datetime.datetime.now().strftime('%I:%M %p')}.")
    def tell_date(self): self.s.speak(f"{datetime.datetime.now().strftime('%A, %B %d, %Y')}.")
    def tell_day(self): self.s.speak(f"Today is {datetime.datetime.now().strftime('%A')}.")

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
        n = cmd.lower()
        for w in ["kill", "end task", "force close"]:
            n = n.replace(w, "")
        n = n.strip().replace(".exe", "")
        if not n:
            return

        from src.config.settings import APPS
        resolved_name = n
        for app_name, app_path in APPS.items():
            if app_name == n or app_name in n:
                basename = os.path.basename(app_path.split(" --")[0].replace('"', ''))
                if basename.lower().endswith(".exe"):
                    resolved_name = basename[:-4]
                    break

        killed = False
        try:
            import pythoncom
            pythoncom.CoInitialize()
            for proc in psutil.process_iter(['name', 'pid']):
                try:
                    proc_name = proc.info['name'].lower()
                    if resolved_name in proc_name or proc_name.replace(".exe", "") == resolved_name:
                        proc.kill()
                        killed = True
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    pass
        except Exception:
            pass

        if killed:
            self.s.speak(f"Closed {resolved_name}.")
        else:
            try:
                flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
                subprocess.run(["taskkill", "/f", "/im", f"{resolved_name}.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
                self.s.speak(f"Closed {resolved_name}.")
            except Exception:
                self.s.speak(f"Couldn't close {resolved_name}.")

    def empty_bin(self):
        try:
            ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x07)
            self.s.speak(f"Bin emptied.")
        except Exception:
            self.s.speak(f"Couldn't empty bin.")

    def screenshot(self):
        d = os.path.join(HOME, "Pictures", "Screenshots")
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, f"ss_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
        pyautogui.screenshot().save(p)
        self.s.speak(f"Screenshot saved.")

    # Math Calculator
    def calculate(self, cmd: str):
        expr = cmd.lower()
        for w in ["calculate", "evaluate", "what is", "solve"]:
            expr = expr.replace(w, "")
        expr = expr.strip()
        
        replacements = {
            "plus": "+", "add": "+",
            "minus": "-", "subtract": "-",
            "times": "*", "multiply": "*", "multiplied by": "*", "x": "*",
            "divided by": "/", "divide": "/",
            "to the power of": "**", "power": "**",
        }
        for word, op in replacements.items():
            expr = expr.replace(word, op)
            
        safe_expr = re.sub(r'[^0-9+\-*/().\s**]', '', expr)
        safe_expr = safe_expr.strip()
        
        if not safe_expr:
            self.s.speak(f"Sorry, I couldn't extract a valid mathematical expression.")
            return
            
        try:
            result = eval(safe_expr, {"__builtins__": None}, {})
            if isinstance(result, float) and result.is_integer():
                result = int(result)
            self.s.speak(f"The answer is {result}.")
        except Exception:
            logger.exception("Math evaluation failed.")
            self.s.speak(f"I couldn't calculate that.")

    # Timers
    def set_timer(self, cmd: str):
        text = cmd.lower()
        pattern = r"(\d+)\s*(second|sec|minute|min|hour|hr)s?"
        matches = re.findall(pattern, text)
        if not matches:
            self.s.speak(f"I couldn't understand the duration for the timer.")
            return
            
        total_seconds = 0
        durations_desc = []
        for val, unit in matches:
            val = int(val)
            if unit.startswith("sec"):
                total_seconds += val
                durations_desc.append(f"{val} second{'s' if val > 1 else ''}")
            elif unit.startswith("min"):
                total_seconds += val * 60
                durations_desc.append(f"{val} minute{'s' if val > 1 else ''}")
            elif unit.startswith("hour") or unit.startswith("hr"):
                total_seconds += val * 3600
                durations_desc.append(f"{val} hour{'s' if val > 1 else ''}")
                
        if total_seconds <= 0:
            self.s.speak(f"Please specify a duration greater than zero.")
            return
            
        desc = ", ".join(durations_desc)
        self.s.speak(f"Setting a timer for {desc}.")
        
        def timer_thread():
            time.sleep(total_seconds)
            try:
                import winsound
                for _ in range(3):
                    winsound.Beep(1000, 500)
            except Exception:
                pass
            self.s.speak(f"Timer for {desc} is up!")
            
        threading.Thread(target=timer_thread, daemon=True).start()

    # Notes & Reminders
    def take_note(self, cmd: str):
        text = cmd.lower()
        note = ""
        for w in ["take a note", "take note", "write a note", "write note", "write reminder", "write a reminder", "save note", "save a note"]:
            if text.startswith(w):
                note = cmd[len(w):].strip()
                break
        if not note:
            for w in ["note", "reminder"]:
                if w in text:
                    note = cmd.split(w, 1)[-1].strip()
                    break
        if not note:
            note = cmd.replace("note", "").replace("reminder", "").strip()
            
        if not note:
            self.s.speak(f"What should the note say?")
            follow = self.s.listen_active()
            if follow:
                note = follow
            else:
                self.s.speak(f"Cancelled note.")
                return
                
        from src.config.settings import NOTES_FILE
        resolved_path = os.path.expandvars(NOTES_FILE)
        os.makedirs(os.path.dirname(resolved_path), exist_ok=True)
        
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %I:%M %p")
        try:
            with open(resolved_path, "a", encoding="utf-8") as f:
                f.write(f"[{timestamp}] {note}\n")
            self.s.speak(f"Note saved.")
        except Exception:
            logger.exception("Failed to save note.")
            self.s.speak(f"I couldn't write the note.")

    def read_notes(self):
        from src.config.settings import NOTES_FILE
        resolved_path = os.path.expandvars(NOTES_FILE)
        if not os.path.exists(resolved_path):
            self.s.speak(f"You don't have any notes saved yet.")
            return
            
        try:
            with open(resolved_path, "r", encoding="utf-8") as f:
                lines = [line.strip() for line in f if line.strip()]
            if not lines:
                self.s.speak(f"Your notes file is empty.")
                return
                
            recent_notes = lines[-5:]
            self.s.speak(f"Here are your most recent notes,:")
            for i, line in enumerate(recent_notes, 1):
                content = line.split("]", 1)[-1].strip()
                self.s.speak(f"Note {i}: {content}")
        except Exception:
            logger.exception("Failed to read notes.")
            self.s.speak(f"I couldn't read your notes.")
            
    def clear_notes(self):
        from src.config.settings import NOTES_FILE
        resolved_path = os.path.expandvars(NOTES_FILE)
        if os.path.exists(resolved_path):
            try:
                os.remove(resolved_path)
                self.s.speak(f"Notes cleared.")
            except Exception:
                self.s.speak(f"Couldn't clear notes.")
        else:
            self.s.speak(f"No notes to clear.")
