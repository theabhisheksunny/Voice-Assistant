"""System handler - power, volume, brightness, network, info."""
import ast
import operator
import os
import ctypes
import datetime
import logging
import re
import time
import subprocess
import threading
import pyautogui
import psutil
import requests
from ctypes import cast, POINTER
from comtypes import CLSCTX_ALL
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
from urllib.parse import quote
from src.execution.router.gatekeeper import RiskGatekeeper
from src.cognition.memory.preferences import UserMemory

logger = logging.getLogger(__name__)
HOME = os.path.expanduser("~")
MAX_TIMER_SECONDS = 24 * 60 * 60
MAX_ACTIVE_TIMERS = 10

_MATH_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_MATH_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _eval_math_node(node):
    if isinstance(node, ast.Expression):
        return _eval_math_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.UnaryOp) and type(node.op) in _MATH_UNARY_OPS:
        return _MATH_UNARY_OPS[type(node.op)](_eval_math_node(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _MATH_BIN_OPS:
        left = _eval_math_node(node.left)
        right = _eval_math_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("Exponent too large")
        return _MATH_BIN_OPS[type(node.op)](left, right)
    raise ValueError("Unsupported math expression")


class SystemHandler:
    def __init__(self, speech):
        self.s = speech
        self._timer_lock = threading.Lock()
        self._active_timers = 0
        self.memory = UserMemory()

    # Power
    def shutdown(self):
        sys_root = os.environ.get("SystemRoot", "C:\\windows")
        shutdown_path = os.path.join(sys_root, "system32", "shutdown.exe")
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        result = subprocess.run([shutdown_path, "/s", "/t", "10"], capture_output=True, text=True, creationflags=flags)
        if result.returncode == 0:
            self.s.speak("Shutting down the system in ten seconds.")
            return True
        logger.error("Shutdown command failed: %s", (result.stderr or result.stdout or "").strip())
        self.s.speak("I couldn't schedule shutdown.")
        return False

    def restart(self):
        sys_root = os.environ.get("SystemRoot", "C:\\windows")
        shutdown_path = os.path.join(sys_root, "system32", "shutdown.exe")
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        result = subprocess.run([shutdown_path, "/r", "/t", "10"], capture_output=True, text=True, creationflags=flags)
        if result.returncode == 0:
            self.s.speak("Restarting the system in ten seconds.")
            return True
        logger.error("Restart command failed: %s", (result.stderr or result.stdout or "").strip())
        self.s.speak("I couldn't schedule restart.")
        return False

    def cancel_shutdown(self):
        sys_root = os.environ.get("SystemRoot", "C:\\windows")
        shutdown_path = os.path.join(sys_root, "system32", "shutdown.exe")
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        result = subprocess.run([shutdown_path, "/a"], capture_output=True, text=True, creationflags=flags)
        if result.returncode == 0:
            self.s.speak("Shutdown cancelled.")
            return True
        logger.error("Cancel shutdown failed: %s", (result.stderr or result.stdout or "").strip())
        self.s.speak("I couldn't cancel shutdown.")
        return False

    def lock(self):
        self.s.speak("Locking.")
        ctypes.windll.user32.LockWorkStation()

    def sleep(self):
        try:
            ctypes.windll.powrprof.SetSuspendState(0, 1, 0)
            self.s.speak("Sleep mode.")
            return True
        except Exception:
            flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            result = subprocess.run(
                ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
                capture_output=True,
                text=True,
                creationflags=flags,
            )
            if result.returncode == 0:
                self.s.speak("Sleep mode.")
                return True
            logger.error("Sleep command failed: %s", (result.stderr or result.stdout or "").strip())
            self.s.speak("I couldn't put the system to sleep.")
            return False

    def hibernate(self):
        sys_root = os.environ.get("SystemRoot", "C:\\windows")
        shutdown_path = os.path.join(sys_root, "system32", "shutdown.exe")
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        result = subprocess.run([shutdown_path, "/h"], capture_output=True, text=True, creationflags=flags)
        if result.returncode == 0:
            self.s.speak("Hibernating.")
            return True
        logger.error("Hibernate command failed: %s", (result.stderr or result.stdout or "").strip())
        self.s.speak("I couldn't hibernate the system.")
        return False

    def logoff(self):
        sys_root = os.environ.get("SystemRoot", "C:\\windows")
        shutdown_path = os.path.join(sys_root, "system32", "shutdown.exe")
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        result = subprocess.run([shutdown_path, "/l"], capture_output=True, text=True, creationflags=flags)
        if result.returncode == 0:
            self.s.speak("Logging off.")
            return True
        logger.error("Logoff command failed: %s", (result.stderr or result.stdout or "").strip())
        self.s.speak("I couldn't log off.")
        return False

    def confirm_action(self, name, func):
        if name == "shutdown":
            self.s.speak("Are you sure you want to shut down?")
        elif name == "restart":
            self.s.speak("Are you sure you want to restart?")
        else:
            self.s.speak(f"Are you sure you want to {name}?")
        r = self.s.listen_active()
        if r and (RiskGatekeeper()._is_affirmative(r) or f"confirm {name}" in r.lower()):
            func()
        else:
            self.s.speak("Cancelled.")

    # Volume
    def _vol(self):
        d = AudioUtilities.GetSpeakers()
        i = d.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return cast(i, POINTER(IAudioEndpointVolume))

    def get_volume(self):
        try:
            import pythoncom
            pythoncom.CoInitialize()
            return int(round(self._vol().GetMasterVolumeLevelScalar() * 100))
        except Exception:
            logger.exception("Could not read system volume.")
            return None

    def _set_volume_value(self, level: int, speak: bool = False):
        target = max(0, min(100, int(level)))
        try:
            import pythoncom
            pythoncom.CoInitialize()
            self._vol().SetMasterVolumeLevelScalar(target / 100, None)
            actual = self.get_volume()
            if actual is None:
                actual = target
            if speak:
                self.s.speak(f"Volume set to {actual} percent.")
            return True
        except Exception:
            logger.exception("Could not set system volume to %s.", target)
            self.s.speak("I can't adjust volume on this device.")
            return False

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
            self.s.speak("Toggled mute.")

    def vol_up(self, cmd: str = ""):
        match = re.search(r"\bby\s+(\d{1,3})\s*(?:percent|%)?", cmd.lower())
        step = int(match.group(1)) if match else 10
        try:
            import pythoncom
            pythoncom.CoInitialize()
            v = self._vol()
            cur = v.GetMasterVolumeLevelScalar()
            new_vol = min(1.0, cur + (step / 100))
            v.SetMasterVolumeLevelScalar(new_vol, None)
            self.s.speak(f"Volume set to {int(new_vol * 100)} percent.")
            return True
        except Exception:
            pyautogui.press("volumeup", presses=5)
            self.s.speak("Volume up.")
            return True

    def vol_down(self, cmd: str = ""):
        match = re.search(r"\bby\s+(\d{1,3})\s*(?:percent|%)?", cmd.lower())
        step = int(match.group(1)) if match else 10
        try:
            import pythoncom
            pythoncom.CoInitialize()
            v = self._vol()
            cur = v.GetMasterVolumeLevelScalar()
            new_vol = max(0.0, cur - (step / 100))
            v.SetMasterVolumeLevelScalar(new_vol, None)
            self.s.speak(f"Volume set to {int(new_vol * 100)} percent.")
            return True
        except Exception:
            pyautogui.press("volumedown", presses=5)
            self.s.speak("Volume down.")
            return True

    def set_volume_level(self, cmd: str):
        match = re.search(r"(\d{1,3})\s*(?:percent|%)?", cmd.lower())
        if not match:
            self.s.speak("Please tell me a volume percentage.")
            return False
        return self._set_volume_value(int(match.group(1)), speak=True)

    def vol_max(self):
        try:
            import pythoncom
            pythoncom.CoInitialize()
            self._vol().SetMasterVolumeLevelScalar(1.0, None)
            self.s.speak("Max volume.")
        except Exception:
            pyautogui.press("volumeup", presses=50)
            self.s.speak("Max volume.")

    # Brightness
    def bright_up(self):
        current = self.get_brightness()
        if current is None:
            self.s.speak("I can't read or adjust brightness on this device.")
            return False
        return self._set_brightness_value(current + 20, speak=True)

    def bright_down(self):
        current = self.get_brightness()
        if current is None:
            self.s.speak("I can't read or adjust brightness on this device.")
            return False
        return self._set_brightness_value(current - 20, speak=True)

    def set_brightness_level(self, cmd: str):
        match = re.search(r"(\d{1,3})\s*(?:percent|%)?", cmd.lower())
        if not match:
            self.s.speak("Please tell me a brightness percentage.")
            return False
        return self._set_brightness_value(int(match.group(1)), speak=True)

    def get_brightness(self):
        try:
            import pythoncom
            pythoncom.CoInitialize()
            import wmi
            c = wmi.WMI(namespace="wmi")
            return int(c.WmiMonitorBrightness()[0].CurrentBrightness)
        except Exception:
            logger.exception("Could not read brightness.")
            return None

    def _set_brightness_value(self, level: int, speak: bool = False):
        target = max(0, min(100, int(level)))
        try:
            import pythoncom
            pythoncom.CoInitialize()
            import wmi
            c = wmi.WMI(namespace="wmi")
            c.WmiMonitorBrightnessMethods()[0].WmiSetBrightness(target, 0)
            actual = self.get_brightness()
            if actual is None:
                if speak:
                    self.s.speak(f"Brightness set to {target} percent, but I couldn't verify it.")
                return True
            if speak:
                self.s.speak(f"Brightness set to {actual} percent.")
            return abs(actual - target) <= 2
        except Exception:
            logger.exception("Could not set brightness to %s.", target)
            if speak:
                self.s.speak("I can't adjust brightness on this device.")
            return False

    def _brightness(self, delta):
        try:
            import pythoncom
            pythoncom.CoInitialize()
            import wmi
            c = wmi.WMI(namespace="wmi")
            cur = c.WmiMonitorBrightness()[0].CurrentBrightness
            c.WmiMonitorBrightnessMethods()[0].WmiSetBrightness(max(0, min(100, cur+delta)), 0)
            self.s.speak("Brightness adjusted.")
        except Exception:
            self.s.speak("Can't adjust brightness.")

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
        result = subprocess.run(["netsh", "interface", "set", "interface", name, "enable"], capture_output=True, text=True, creationflags=flags)
        if result.returncode == 0:
            self.s.speak("WiFi on.")
            return True
        else:
            logger.error("WiFi enable failed for interface %s: %s", name, result.stderr.strip())
            self.s.speak("I couldn't turn WiFi on.")
            return False

    def wifi_off(self):
        name = self._wifi_interface()
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        result = subprocess.run(["netsh", "interface", "set", "interface", name, "disable"], capture_output=True, text=True, creationflags=flags)
        if result.returncode == 0:
            self.s.speak("WiFi off.")
            return True
        else:
            logger.error("WiFi disable failed for interface %s: %s", name, result.stderr.strip())
            self.s.speak("I couldn't turn WiFi off.")
            return False

    def bluetooth(self):
        try:
            os.startfile("ms-settings:bluetooth")
            self.s.speak("Bluetooth settings.")
        except Exception:
            flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            subprocess.Popen(["explorer.exe", "ms-settings:bluetooth"], creationflags=flags)
            self.s.speak("Bluetooth settings.")

    # Info
    def battery(self):
        b = psutil.sensors_battery()
        if b: self.s.speak(f"Battery {b.percent}%, {'plugged in' if b.power_plugged else 'on battery'}.")
        else: self.s.speak("No battery detected.")

    def status(self):
        c = psutil.cpu_percent(interval=1); m = psutil.virtual_memory().percent
        self.s.speak(f"CPU {c}%, RAM {m}%.")

    def disk(self):
        d = psutil.disk_usage("C:\\")
        self.s.speak(f"C drive: {d.free//(1024**3)} GB free of {d.total//(1024**3)} GB.")

    def ip(self):
        try: self.s.speak(f"IP: {requests.get('https://api.ipify.org',timeout=5).text}.")
        except Exception: self.s.speak("Can't fetch IP.")

    def uptime(self):
        d = int(time.time() - psutil.boot_time())
        self.s.speak(f"Uptime: {d//3600}h {(d%3600)//60}m.")

    # Weather
    def weather(self, cmd):
        city = self._weather_city(cmd) or self.memory.get("weather_city", "")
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
            self.s.speak("Weather unavailable.")

    def set_default_weather_city(self, cmd: str):
        city = self._preference_value(cmd, [
            "set default weather city to",
            "set weather city to",
            "remember my weather city as",
            "remember my city as",
            "set default location to",
        ])
        if not city:
            self.s.speak("Please tell me the city to remember.")
            return False
        if self.memory.set("weather_city", city):
            self.s.speak(f"I'll use {city.title()} for weather.")
            return True
        self.s.speak("I couldn't save that preference.")
        return False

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

    def _preference_value(self, cmd: str, prefixes: list) -> str:
        text = (cmd or "").lower().strip()
        for prefix in prefixes:
            if text.startswith(prefix):
                return cmd[len(prefix):].strip()
        return ""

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
        pid_match = re.search(r"\bpid\s+(\d+)\b", n)
        if pid_match:
            return self._kill_pid(int(pid_match.group(1)))

        for w in ["kill", "end task", "force close"]:
            n = n.replace(w, "")
        n = n.strip().replace(".exe", "")
        if not n:
            self.s.speak("Which process should I close?")
            return False

        from src.config.settings import APPS
        resolved_name = n
        for app_name, app_path in APPS.items():
            if app_name == n or app_name in n:
                basename = os.path.basename(app_path.split(" --")[0].replace('"', ''))
                if basename.lower().endswith(".exe"):
                    resolved_name = basename[:-4]
                    break

        killed = False
        target_proc = resolved_name.lower().strip().replace(".exe", "")
        try:
            import pythoncom
            pythoncom.CoInitialize()
            for proc in psutil.process_iter(['name', 'pid']):
                try:
                    proc_name = (proc.info['name'] or "").lower()
                    proc_base = proc_name[:-4] if proc_name.endswith(".exe") else proc_name
                    if proc_base == target_proc:
                        proc.kill()
                        killed = True
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    pass
        except Exception:
            pass

        if killed:
            self.s.speak(f"Closed {resolved_name}.")
            return True
        else:
            try:
                flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
                result = subprocess.run(
                    ["taskkill", "/f", "/im", f"{resolved_name}.exe"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    text=True,
                    creationflags=flags,
                )
                if result.returncode == 0:
                    self.s.speak(f"Closed {resolved_name}.")
                    return True
                logger.error("taskkill failed for %s.exe: %s", resolved_name, (result.stderr or "").strip())
                self.s.speak(f"Couldn't close {resolved_name}.")
                return False
            except Exception:
                logger.exception("Failed to run taskkill for %s.", resolved_name)
                self.s.speak(f"Couldn't close {resolved_name}.")
                return False

    def _kill_pid(self, pid: int):
        try:
            proc = psutil.Process(pid)
            name = proc.name()
            proc.kill()
            try:
                proc.wait(timeout=5)
            except psutil.TimeoutExpired:
                logger.error("Process PID %s did not exit after kill request.", pid)
                self.s.speak(f"Couldn't close process {pid}.")
                return False
            if psutil.pid_exists(pid):
                self.s.speak(f"Couldn't close process {pid}.")
                return False
            self.s.speak(f"Closed {name} with process ID {pid}.")
            return True
        except psutil.NoSuchProcess:
            self.s.speak(f"Process {pid} is not running.")
            return False
        except psutil.AccessDenied:
            logger.exception("Access denied while killing PID %s.", pid)
            self.s.speak(f"I don't have permission to close process {pid}.")
            return False
        except Exception:
            logger.exception("Failed to kill PID %s.", pid)
            self.s.speak(f"Couldn't close process {pid}.")
            return False

    def empty_bin(self):
        try:
            ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x07)
            self.s.speak("Bin emptied.")
        except Exception:
            self.s.speak("Couldn't empty bin.")

    def screenshot(self):
        d = os.path.join(HOME, "Pictures", "Screenshots")
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, f"ss_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
        pyautogui.screenshot().save(p)
        self.s.speak("Screenshot saved.")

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
            self.s.speak("Sorry, I couldn't extract a valid mathematical expression.")
            return

        # Prevent massive exponentiation DoS
        exponents = re.findall(r'\*\*\s*(\d+)', safe_expr)
        for exp_str in exponents:
            if int(exp_str) > 100:
                self.s.speak("The exponent is too large. I cannot calculate that.")
                return
            
        try:
            tree = ast.parse(safe_expr, mode="eval")
            result = _eval_math_node(tree)
            if isinstance(result, float) and result.is_integer():
                result = int(result)
            self.s.speak(f"The answer is {result}.")
        except Exception:
            logger.exception("Math evaluation failed.")
            self.s.speak("I couldn't calculate that.")

    # Timers
    def set_timer(self, cmd: str):
        text = cmd.lower()
        pattern = r"(\d+)\s*(second|sec|minute|min|hour|hr)s?"
        matches = re.findall(pattern, text)
        if not matches:
            self.s.speak("I couldn't understand the duration for the timer.")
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
            self.s.speak("Please specify a duration greater than zero.")
            return
        if total_seconds > MAX_TIMER_SECONDS:
            self.s.speak("Please set a timer for twenty four hours or less.")
            return False
        with self._timer_lock:
            if self._active_timers >= MAX_ACTIVE_TIMERS:
                self.s.speak("Too many timers are already running.")
                return False
            self._active_timers += 1
            
        desc = ", ".join(durations_desc)
        self.s.speak(f"Setting a timer for {desc}.")
        
        def timer_thread():
            try:
                time.sleep(total_seconds)
                import winsound
                for _ in range(3):
                    winsound.Beep(1000, 500)
            except Exception:
                pass
            finally:
                with self._timer_lock:
                    self._active_timers = max(0, self._active_timers - 1)
            self.s.speak(f"Timer for {desc} is up!")
            
        threading.Thread(target=timer_thread, daemon=True).start()
        return True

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
            self.s.speak("What should the note say?")
            follow = self.s.listen_active()
            if follow:
                note = follow
            else:
                self.s.speak("Cancelled note.")
                return
                
        from src.config.settings import NOTES_FILE
        resolved_path = os.path.expandvars(NOTES_FILE)
        os.makedirs(os.path.dirname(resolved_path), exist_ok=True)
        
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %I:%M %p")
        try:
            with open(resolved_path, "a", encoding="utf-8") as f:
                f.write(f"[{timestamp}] {note}\n")
            self.s.speak("Note saved.")
        except Exception:
            logger.exception("Failed to save note.")
            self.s.speak("I couldn't write the note.")

    def read_notes(self):
        from src.config.settings import NOTES_FILE
        resolved_path = os.path.expandvars(NOTES_FILE)
        if not os.path.exists(resolved_path):
            self.s.speak("You don't have any notes saved yet.")
            return
            
        try:
            with open(resolved_path, "r", encoding="utf-8") as f:
                lines = [line.strip() for line in f if line.strip()]
            if not lines:
                self.s.speak("Your notes file is empty.")
                return
                
            recent_notes = lines[-5:]
            self.s.speak("Here are your most recent notes,:")
            for i, line in enumerate(recent_notes, 1):
                content = line.split("]", 1)[-1].strip()
                self.s.speak(f"Note {i}: {content}")
        except Exception:
            logger.exception("Failed to read notes.")
            self.s.speak("I couldn't read your notes.")
            
    def clear_notes(self):
        from src.config.settings import NOTES_FILE
        resolved_path = os.path.expandvars(NOTES_FILE)
        if os.path.exists(resolved_path):
            try:
                os.remove(resolved_path)
                self.s.speak("Notes cleared.")
            except Exception:
                self.s.speak("Couldn't clear notes.")
        else:
            self.s.speak("No notes to clear.")
