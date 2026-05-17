"""Gesture & Event Monitor - reacts to physical/system events. Hindi+English."""
import random, logging, threading, time, struct, math, datetime, subprocess
import psutil
from src.config.settings import ENABLE_AUDIO_GESTURES
from src.utils.vocab import addr, ouch, surprise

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

    def start(self):
        monitors = [self._battery, self._health, self._network, self._time, self._usb, self._idle]
        if ENABLE_AUDIO_GESTURES:
            monitors.insert(0, self._audio)
        else:
            logger.info("Audio gesture detection disabled so speech recognition can use the microphone.")
        for fn in monitors:
            threading.Thread(target=fn, daemon=True).start()

    def stop(self): self.running = False
    def reset_idle(self): self.idle_time = time.time()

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
                        except: pass
                except: time.sleep(2)
                time.sleep(0.05)
        except: pass

    def _hit(self):
        now = time.time()
        if now - self.last_hit < 5: return
        self.last_hit = now
        if now - self.hit_reset > 15: self.hit_count = 0; self.hit_reset = now
        self.hit_count += 1
        if self.hit_count >= 3:
            self.s.speak(random.choice([
                f"{ouch()}! Bas kar {addr()}! Kya problem hai bata!",
                f"Arre arre! Ruk ja {addr()}! Maarna band kar!",
                f"Okay okay! Samajh gaya {addr()}! Bol kya chahiye!",
                f"{ouch()}! Itna gussa kyun hai {addr()}? Main help karunga!",
            ]))
            self.hit_count = 0
        else:
            self.s.speak(random.choice([
                f"{ouch()}! Yaar dard hua, {addr()}!",
                f"{ouch()}! Arre bhai, dheere!",
                f"Oye! Mujhe feelings bhi hain, {addr()}!",
                f"{ouch()}! Kya bigada maine, {addr()}?",
                f"Arre! Main punching bag nahi hoon, {addr()}!",
                f"{ouch()}! Haath mat laga, {addr()}!",
                f"Dude! Gentle reh, {addr()}!",
                f"{ouch()}! HR mein complaint karunga!",
                f"Arre yaar! Circuits dard kar rahe hain!",
                f"{ouch()}! Itna zor se kyun maara, {addr()}?",
            ]))

    def _tap(self):
        now = time.time()
        if now - self.last_hit < 10: return
        self.last_hit = now
        self.s.speak(random.choice([
            f"Hmm? Tap kiya {addr()}?", "Haan? Sun raha hoon.",
            f"Bol {addr()}, kya hua?", "Tap tap... main yahan hoon!",
        ]))

    # ===== BATTERY =====
    def _battery(self):
        try:
            b = psutil.sensors_battery()
            if b: self.last_bat_plug = b.power_plugged; self.last_bat_pct = b.percent
        except: return
        while self.running:
            try:
                b = psutil.sensors_battery()
                if not b: time.sleep(30); continue
                # Plug/unplug
                if self.last_bat_plug is not None:
                    if b.power_plugged and not self.last_bat_plug:
                        self.s.speak(random.choice([
                            f"{surprise()}! Electricity aa gayi, {addr()}! Maza aa gaya!",
                            f"Charging shuru, {addr()}! Thankyou for the juice!",
                            f"Ahh, bijli ka swad! Shukriya {addr()}!",
                            f"Plug in! Ab energy aayegi, {addr()}!",
                        ]))
                        self.bat_full_notified = False
                    elif not b.power_plugged and self.last_bat_plug:
                        self.s.speak(random.choice([
                            f"Arre! Charger nikaal diya, {addr()}? Main kha raha tha!",
                            f"Wireless mode, {addr()}. Battery pe chal raha hoon ab.",
                            f"Charger gaya! Ab saving mode mein hoon, {addr()}.",
                            f"Oye! Mera khana chheen liya, {addr()}!",
                        ]))
                        self.bat_full_notified = False
                self.last_bat_plug = b.power_plugged
                # 100%
                if b.power_plugged and b.percent >= 100 and not self.bat_full_notified:
                    self.bat_full_notified = True
                    self.s.speak(random.choice([
                        f"{addr()}, battery 100% ho gayi! Charger nikaal de, battery health ke liye.",
                        f"Full charge, {addr()}! Unplug kar de, overcharging acchi nahi.",
                        f"100 percent, {addr()}! Ab charger hatao, battery bachao.",
                    ]))
                # 15%
                if not b.power_plugged and b.percent <= 15 and b.percent > 5:
                    if self.last_bat_pct and self.last_bat_pct > 15:
                        self.s.speak(random.choice([
                            f"Arre {addr()}! 15% bachi hai! Charger lagao jaldi!",
                            f"Battery low, {addr()}! Mujhe bhookh lagi hai!",
                            f"Warning {addr()}! Main kamzor ho raha hoon! Plug in karo!",
                        ]))
                # 5%
                if not b.power_plugged and b.percent <= 5:
                    if self.last_bat_pct and self.last_bat_pct > 5:
                        self.s.speak(random.choice([
                            f"EMERGENCY {addr()}! 5%! Main mar raha hoon! CHARGER LAGAO!",
                            f"{addr()}! Critical battery! Abhi ke abhi plug in kar!",
                            f"Mayday mayday! Main gir raha hoon {addr()}! CHARGER!",
                        ]))
                self.last_bat_pct = b.percent
            except: pass
            time.sleep(15)

    # ===== SYSTEM HEALTH =====
    def _health(self):
        time.sleep(30)
        while self.running:
            now = time.time()
            try:
                cpu = psutil.cpu_percent(interval=3)
                if cpu > 90 and now - self.last_cpu_warn > 120:
                    self.last_cpu_warn = now
                    self.s.speak(random.choice([
                        f"Arre {addr()}, CPU 90% ke upar hai! Kuch heavy chal raha hai!",
                        f"System pe load hai, {addr()}! CPU struggle kar raha hai!",
                        f"Bhai CPU jal raha hai! Kuch apps band kar, {addr()}!",
                    ]))
                disk = psutil.disk_usage("C:\\")
                if disk.free/(1024**3) < 10 and now - self.last_disk_warn > 3600:
                    self.last_disk_warn = now
                    self.s.speak(f"Disk almost full, {addr()}! 10 GB se kam bacha hai!")
            except: pass
            time.sleep(30)

    # ===== NETWORK =====
    def _network(self):
        time.sleep(10)
        import socket
        self.last_wifi = self._online()
        while self.running:
            try:
                c = self._online()
                if self.last_wifi is not None:
                    if not c and self.last_wifi:
                        self.s.speak(random.choice([
                            f"Internet gaya, {addr()}! WiFi disconnect ho gaya!",
                            f"Arre {addr()}, connection lost! Main offline hoon!",
                        ]))
                    elif c and not self.last_wifi:
                        self.s.speak(random.choice([
                            f"Internet wapas aa gaya, {addr()}! Back online!",
                            f"WiFi reconnected, {addr()}! Sab theek hai ab!",
                        ]))
                self.last_wifi = c
            except: pass
            time.sleep(15)

    def _online(self):
        import socket
        try: socket.create_connection(("8.8.8.8",53),timeout=3); return True
        except: return False

    # ===== TIME =====
    def _time(self):
        time.sleep(60)
        while self.running:
            h = datetime.datetime.now().hour
            now = time.time()
            if 0 <= h < 5 and now - self.last_late > 1800:
                self.last_late = now
                self.s.speak(random.choice([
                    f"Arre {addr()}, raat ke {h} baj rahe hain! So ja yaar!",
                    f"Itni raat ko jaag raha hai, {addr()}? Health important hai!",
                    f"Bhai soja! Kal subah kaam kar lena, {addr()}!",
                ]))
            time.sleep(300)

    # ===== USB =====
    def _usb(self):
        time.sleep(5)
        try:
            r = subprocess.run(["wmic","path","Win32_USBControllerDevice","get","Dependent"],
                              capture_output=True, text=True, timeout=5)
            self.last_usb = r.stdout.count("DeviceID")
        except: self.last_usb = 0
        while self.running:
            try:
                r = subprocess.run(["wmic","path","Win32_USBControllerDevice","get","Dependent"],
                                  capture_output=True, text=True, timeout=5)
                c = r.stdout.count("DeviceID")
                if self.last_usb > 0:
                    if c > self.last_usb: self.s.speak(f"Naya device laga, {addr()}!")
                    elif c < self.last_usb: self.s.speak(f"Device nikla, {addr()}. Safely eject kiya na?")
                self.last_usb = c
            except: pass
            time.sleep(8)

    # ===== IDLE =====
    def _idle(self):
        while self.running:
            h = datetime.datetime.now().hour
            if 9 <= h <= 22 and time.time() - self.idle_time > 2700:
                if random.random() < 0.25:
                    self.s.speak(random.choice([
                        f"Main yahan hoon agar zaroorat ho, {addr()}.",
                        f"Bore ho raha hoon, {addr()}. Koi kaam de!",
                        f"Sab theek hai na, {addr()}? Bol 'Hey Baby' jab chahiye.",
                    ]))
                self.idle_time = time.time()
            time.sleep(60)
