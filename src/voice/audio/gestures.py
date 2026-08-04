"""Gesture & Event Monitor - reacts to physical/system events. Hindi+English."""
import random
import logging
import threading
import time
import struct
import math
import datetime
import os
import sys
import psutil
if sys.platform == 'win32':
    import winreg
from src.config.settings import ENABLE_AUDIO_GESTURES

logger = logging.getLogger(__name__)


class GestureMonitor:
    def __init__(self, speech):
        self.s = speech
        self.running = True
        self.last_hit = 0
        self.hit_count = 0
        self.hit_reset = 0
        self.last_bat_plug = None
        self.last_bat_pct = None
        self.bat_full_notified = False
        self.last_wifi = None
        self.last_cpu_warn = 0
        self.last_disk_warn = 0
        self.last_late = 0
        self.idle_time = time.time()
        self.last_usb = 0
        self._last_monitor_warning = {}

    def start(self):
        monitors = [self._battery, self._health, self._network, self._time, self._usb, self._idle]
        if ENABLE_AUDIO_GESTURES:
            monitors.insert(0, self._audio)
        else:
            logger.info("Audio gesture detection disabled so speech recognition can use the microphone.")
        for fn in monitors:
            threading.Thread(target=fn, daemon=True).start()

    def stop(self):
        self.running = False

    def reset_idle(self):
        self.idle_time = time.time()

    # ===== HIT DETECTION =====
    def _audio(self):
        try:
            import speech_recognition as sr
            rec = sr.Recognizer()
            while self.running:
                try:
                    with sr.Microphone() as src:
                        rec.adjust_for_ambient_noise(src, duration=0.2)
                        try:
                            a = rec.listen(src, timeout=2, phrase_time_limit=0.3)
                            raw = a.get_raw_data()
                            if raw and len(raw) > 100:
                                n = len(raw)//2
                                shorts = struct.unpack(f"{n}h", raw[:n*2])
                                rms = math.sqrt(sum(x**2 for x in shorts)/n)
                                if rms > 18000: self._hit()
                                elif rms > 12000 and random.random() < 0.15: self._tap()
                        except Exception:
                            self._log_monitor_warning("audio_sample", "Audio gesture sample failed.")
                except Exception:
                    self._log_monitor_warning("audio_mic", "Audio gesture microphone cycle failed.")
                    time.sleep(2)
                time.sleep(0.05)
        except Exception:
            logger.exception("Audio gesture monitor stopped unexpectedly.")

    def _hit(self):
        now = time.time()
        if now - self.last_hit < 5: return
        self.last_hit = now
        if now - self.hit_reset > 15: self.hit_count = 0; self.hit_reset = now
        self.hit_count += 1
        if self.hit_count >= 3:
            self.s.speak(random.choice([
                "Please stop. I would appreciate it if you didn't hit me.",
                "That is enough. Please stop hitting me.",
                "I am here to help, but please do not shake or hit the system."
            ]))
            self.hit_count = 0
        else:
            self.s.speak(random.choice([
                "Ouch. Please be gentle.",
                "That hurt. Please do not do that.",
                "Please do not hit my sensors.",
                "I would appreciate if you stopped shaking or hitting the device."
            ]))

    def _tap(self):
        now = time.time()
        if now - self.last_hit < 10: return
        self.last_hit = now
        self.s.speak(random.choice([
            "Yes? I am listening.",
            "How can I help you?",
            "I'm here. What do you need?"
        ]))

    # ===== BATTERY =====
    def _battery(self):
        try:
            b = psutil.sensors_battery()
            if b: self.last_bat_plug = b.power_plugged; self.last_bat_pct = b.percent
        except Exception:
            self._log_monitor_warning("battery_init", "Battery monitor initialization failed.")
            return
        while self.running:
            try:
                b = psutil.sensors_battery()
                if not b: time.sleep(30); continue
                # Plug/unplug
                if self.last_bat_plug is not None:
                    if b.power_plugged and not self.last_bat_plug:
                        self.s.speak(random.choice([
                            "Power source connected. Charging started.",
                            "External power detected. Charging.",
                            "Charger connected successfully."
                        ]))
                        self.bat_full_notified = False
                    elif not b.power_plugged and self.last_bat_plug:
                        self.s.speak(random.choice([
                            "Power source disconnected. Running on battery power.",
                            "Charger unplugged.",
                            "External power disconnected. Switching to battery mode."
                        ]))
                        self.bat_full_notified = False
                self.last_bat_plug = b.power_plugged
                # 100%
                if b.power_plugged and b.percent >= 100 and not self.bat_full_notified:
                    self.bat_full_notified = True
                    self.s.speak(random.choice([
                        "Battery is fully charged. You may unplug the charger.",
                        "Battery charge is complete.",
                        "Battery is at one hundred percent."
                    ]))
                # 15%
                if not b.power_plugged and b.percent <= 15 and b.percent > 5:
                    if self.last_bat_pct and self.last_bat_pct > 15:
                        self.s.speak(random.choice([
                            "Battery is low. Please connect a power source.",
                            "Warning: Battery level is at fifteen percent.",
                            "Please connect your charger soon. Battery is low."
                        ]))
                # 5%
                if not b.power_plugged and b.percent <= 5:
                    if self.last_bat_pct and self.last_bat_pct > 5:
                        self.s.speak(random.choice([
                            "Critical warning: Battery level is at five percent. Please connect your charger immediately.",
                            "Battery level is critical. Please plug in the device.",
                            "System is running out of power. Connect the charger now."
                        ]))
                self.last_bat_pct = b.percent
            except Exception:
                self._log_monitor_warning("battery", "Battery monitor poll failed.")
            time.sleep(30)

    # ===== SYSTEM HEALTH =====
    def _health(self):
        try:
            psutil.cpu_percent(interval=None)
        except Exception:
            self._log_monitor_warning("health_init", "System health monitor initialization failed.")
        time.sleep(30)
        while self.running:
            now = time.time()
            try:
                cpu = psutil.cpu_percent(interval=None)
                if cpu > 90 and now - self.last_cpu_warn > 120:
                    self.last_cpu_warn = now
                    self.s.speak(random.choice([
                        "Warning: CPU usage is above ninety percent.",
                        "High system workload detected. CPU usage is very high.",
                        "System load is elevated. You may want to close some applications."
                    ]))
                disk = psutil.disk_usage("C:\\")
                if disk.free/(1024**3) < 10 and now - self.last_disk_warn > 3600:
                    self.last_disk_warn = now
                    self.s.speak("Warning: Disk space is extremely low. Less than ten gigabytes remaining.")
            except Exception:
                self._log_monitor_warning("health", "System health monitor poll failed.")
            time.sleep(60)

    # ===== NETWORK =====
    def _network(self):
        time.sleep(10)
        self.last_wifi = self._online()
        while self.running:
            try:
                c = self._online()
                if self.last_wifi is not None:
                    if not c and self.last_wifi:
                        self.s.speak(random.choice([
                            "Internet connection lost. I am currently offline.",
                            "Network connection disconnected.",
                            "Warning: Internet connection has been lost."
                        ]))
                    elif c and not self.last_wifi:
                        self.s.speak(random.choice([
                            "Internet connection restored. I am back online.",
                            "Network connection reconnected.",
                            "Internet connection is active again."
                        ]))
                self.last_wifi = c
            except Exception:
                self._log_monitor_warning("network", "Network monitor poll failed.")
            time.sleep(60)

    def _online(self):
        import socket
        try:
            socket.create_connection(("8.8.8.8", 53), timeout=3)
            return True
        except Exception:
            return False

    # ===== TIME =====
    def _time(self):
        time.sleep(60)
        while self.running:
            h = datetime.datetime.now().hour
            now = time.time()
            if 0 <= h < 5 and now - self.last_late > 1800:
                self.last_late = now
                self.s.speak(random.choice([
                    "It is past midnight. You should consider taking a break and getting some rest.",
                    "Late night detected. Remember to rest, sleep is important for your health.",
                    "It is late. Please consider saving your work and going to sleep."
                ]))
            time.sleep(300)

    # ===== USB =====
    def _usb(self):
        time.sleep(5)

        def count_usb_devices():
            if os.name != 'nt':
                return 0
            count = 0
            try:
                usb_key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Enum\USB")
                devices_count, _, _ = winreg.QueryInfoKey(usb_key)
                for i in range(devices_count):
                    try:
                        device_id = winreg.EnumKey(usb_key, i)
                        device_key = winreg.OpenKey(usb_key, device_id)
                        instances_count, _, _ = winreg.QueryInfoKey(device_key)
                        for j in range(instances_count):
                            try:
                                instance_id = winreg.EnumKey(device_key, j)
                                control_path = f"SYSTEM\\CurrentControlSet\\Enum\\USB\\{device_id}\\{instance_id}\\Control"
                                try:
                                    control_key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, control_path)
                                    winreg.CloseKey(control_key)
                                    count += 1
                                except FileNotFoundError:
                                    pass
                            except OSError:
                                pass
                        winreg.CloseKey(device_key)
                    except OSError:
                        pass
                winreg.CloseKey(usb_key)
            except Exception as e:
                logger.error(f"Error querying USB registry: {e}")
            return count

        self.last_usb = count_usb_devices()
        while self.running:
            try:
                c = count_usb_devices()
                if self.last_usb > 0:
                    if c > self.last_usb:
                        self.s.speak("New USB device connected.")
                    elif c < self.last_usb:
                        self.s.speak("USB device disconnected.")
                self.last_usb = c
            except Exception as e:
                logger.error(f"Error in USB monitor: {e}")
            time.sleep(20)

    # ===== IDLE =====
    def _idle(self):
        while self.running:
            h = datetime.datetime.now().hour
            if 9 <= h <= 22 and time.time() - self.idle_time > 2700:
                if random.random() < 0.25:
                    self.s.speak(random.choice([
                        "I am here if you need any assistance.",
                        "Please let me know if there is anything I can help you with.",
                        "All systems are ready. Just call me when you need me."
                    ]))
                self.idle_time = time.time()
            time.sleep(120)

    def _log_monitor_warning(self, monitor_name: str, message: str, throttle_seconds: int = 300):
        now = time.time()
        last = self._last_monitor_warning.get(monitor_name)
        if last is not None and now - last < throttle_seconds:
            return
        self._last_monitor_warning[monitor_name] = now
        logger.warning("%s Monitor: %s", monitor_name, message, exc_info=True)
