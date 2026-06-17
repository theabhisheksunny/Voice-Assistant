"""Visual Overlay - transparent click-through screen boundary glow (Siri-like)."""
import tkinter as tk
import threading
import time
import math
import colorsys
import os
import logging
import queue

logger = logging.getLogger(__name__)


class VisualOverlay:
    def __init__(self):
        self.state = "idle"  # idle, listening, processing, speaking
        self.intelligence_active = False
        self.user_interaction_active = False
        self.root = None
        self.canvas = None
        self.running = True
        self.phase = 0.0
        self.width = 0
        self.height = 0
        self.border_width = 8
        self._cached_segments = None
        self._cached_w = 0
        self._cached_h = 0
        self.queue = queue.Queue()
        self.audio_amplitude = 0.0
        self.current_amplitude = 0.0
        self._start_mic_listener()
        self.thread = threading.Thread(target=self._run, name="BabyOverlay", daemon=True)
        self.thread.start()

    def set_state(self, state):
        self.queue.put(("state", state))

    def _change_state(self, state):
        if self.state == state:
            return
        logger.info("Visual overlay state change: %s -> %s", self.state, state)
        self.state = state
        
        # When active and in a user session, bring window to front and reinforce styles
        if (state != "idle" or self.intelligence_active) and self.user_interaction_active and self.root:
            try:
                self.root.lift()
                self.root.attributes("-topmost", True)
                hwnd = self.root.winfo_id()
                self._apply_win_styles(hwnd)
            except Exception:
                pass

    def set_intelligence_active(self, active):
        self.queue.put(("intelligence", active))

    def _change_intelligence(self, active):
        if self.intelligence_active == active:
            return
        logger.info("Visual overlay intelligence active: %s -> %s", self.intelligence_active, active)
        self.intelligence_active = active
        
        # When active and in a user session, bring window to front and reinforce styles
        if (active or self.state != "idle") and self.user_interaction_active and self.root:
            try:
                self.root.lift()
                self.root.attributes("-topmost", True)
                hwnd = self.root.winfo_id()
                self._apply_win_styles(hwnd)
            except Exception:
                pass

    def set_user_interaction_active(self, active):
        self.queue.put(("user_interaction", active))

    def _change_user_interaction(self, active):
        if self.user_interaction_active == active:
            return
        logger.info("Visual overlay user interaction active: %s -> %s", self.user_interaction_active, active)
        self.user_interaction_active = active
        
        # When active, bring window to front and reinforce styles
        if active and self.root:
            try:
                self.root.lift()
                self.root.attributes("-topmost", True)
                hwnd = self.root.winfo_id()
                self._apply_win_styles(hwnd)
            except Exception:
                pass

    def stop(self):
        self.running = False
        self.queue.put(("stop", None))

    def _check_queue(self):
        if not self.running:
            return
        try:
            while True:
                action, value = self.queue.get_nowait()
                if action == "state":
                    self._change_state(value)
                elif action == "intelligence":
                    self._change_intelligence(value)
                elif action == "user_interaction":
                    self._change_user_interaction(value)
                elif action == "stop":
                    if self.root:
                        try:
                            self.root.destroy()
                        except Exception:
                            pass
                        return
                self.queue.task_done()
        except queue.Empty:
            pass
        
        if self.running and self.root:
            try:
                self.root.after(50, self._check_queue)
            except Exception:
                pass

    def _run(self):
        try:
            self.root = tk.Tk()
            self.root.title("Baby Visual Overlay")
            
            # Configure borderless window
            self.root.overrideredirect(True)
            self.root.attributes("-topmost", True)
            
            # Retrieve display coordinates
            self.width = self.root.winfo_screenwidth()
            self.height = self.root.winfo_screenheight()
            self.root.geometry(f"{self.width}x{self.height}+0+0")
            
            # Configure transparent color key
            trans_color = "#010101"  # off-black key
            self.root.config(bg=trans_color)
            self.root.wm_attributes("-transparentcolor", trans_color)
            
            # Map/update the window so it is realized in Windows
            self.root.update()

            # Apply Win32 EX styles (click-through, layered, no-activate) to the top-level window
            hwnd = self.root.winfo_id()
            self._apply_win_styles(hwnd)

            self.canvas = tk.Canvas(self.root, width=self.width, height=self.height, 
                                    bg=trans_color, highlightthickness=0)
            self.canvas.pack(fill="both", expand=True)

            self._check_queue()
            self._animate()
            
            self.root.mainloop()
        except Exception:
            logger.exception("Overlay GUI loop failed.")

    def _apply_win_styles(self, hwnd):
        if os.name != 'nt':
            return
        import ctypes
        GWL_EXSTYLE = -20
        WS_EX_TRANSPARENT = 0x00000020
        WS_EX_LAYERED = 0x00080000
        WS_EX_NOACTIVATE = 0x08000000
        WS_EX_TOPMOST = 0x00000008
        GA_ROOT = 2
        
        try:
            # Find the top-level root window parent handle for Tkinter's window
            toplevel_hwnd = ctypes.windll.user32.GetAncestor(hwnd, GA_ROOT)
            if not toplevel_hwnd:
                toplevel_hwnd = hwnd
                
            style = ctypes.windll.user32.GetWindowLongW(toplevel_hwnd, GWL_EXSTYLE)
            new_style = style | WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_NOACTIVATE | WS_EX_TOPMOST
            ctypes.windll.user32.SetWindowLongW(toplevel_hwnd, GWL_EXSTYLE, new_style)
            
            # Force apply changes with SetWindowPos frame change flags
            ctypes.windll.user32.SetWindowPos(
                toplevel_hwnd, -1, 0, 0, 0, 0,
                0x0002 | 0x0001 | 0x0010 | 0x0040 | 0x0020
            )
            logger.info("Successfully applied click-through and non-focusable styles to top-level HWND: %s", toplevel_hwnd)
        except Exception:
            logger.exception("Failed to apply native win32 styles to overlay.")

    def _animate(self):
        if not self.running:
            return
            
        try:
            # Smoothly decay amplitude
            self.current_amplitude = getattr(self, "current_amplitude", 0.0) * 0.85 + getattr(self, "audio_amplitude", 0.0) * 0.15
            
            # Speak state procedural syllable envelope simulation
            if self.state == "speaking":
                t = time.time()
                # Procedural voice fluctuation simulation
                envelope = abs(math.sin(t * 6.5) * math.cos(t * 2.3)) + 0.12 * math.sin(t * 18.0)
                envelope = max(0.05, min(1.0, envelope))
                self.current_amplitude = self.current_amplitude * 0.65 + envelope * 0.35

            active = (self.state != "idle" or self.intelligence_active) and self.user_interaction_active
            if active:
                self.canvas.delete("all")
                
                # Speed and pulse intensity based on voice assistant state
                pulse = 1.0
                if self.state == "wakeword_detected":
                    self.phase += 0.15  # rapid pulsing glow for wake detection
                    pulse = 1.0 + 0.35 * math.sin(self.phase * 8.0)
                elif self.intelligence_active or self.state == "executing" or self.state == "processing":
                    self.phase += 0.06  # smooth rapid thinking flow
                    pulse = 1.0 + 0.15 * math.sin(self.phase * 3.5)
                elif self.state == "listening":
                    self.phase += 0.03  # calm listening flow
                    pulse = 1.0 + self.current_amplitude * 0.65
                elif self.state == "speaking":
                    self.phase += 0.045
                    pulse = 1.0 + self.current_amplitude * 0.45
                elif self.state == "thinking":
                    self.phase += 0.08
                    pulse = 1.0 + 0.20 * math.sin(self.phase * 6.0)
                elif self.state == "error":
                    self.phase += 0.07
                    pulse = 1.0 + 0.30 * math.sin(self.phase * 5.0)
                
                self._draw_glowing_border(pulse)
            else:
                self.canvas.delete("all")
        except Exception:
            logger.exception("Overlay animation frame render failed.")
            
        if self.running and self.root:
            try:
                self.root.after(16, self._animate)  # ~60 fps
            except Exception:
                pass

    def _get_glow_color(self, r, g, b, alpha):
        ir = int(r * 255 * alpha)
        ig = int(g * 255 * alpha)
        ib = int(b * 255 * alpha)
        # Avoid transparent color key #010101 clashing (which causes transparent holes)
        if ir == 1 and ig == 1 and ib == 1:
            ir, ig, ib = 2, 2, 2
        return f"#{ir:02x}{ig:02x}{ib:02x}"

    def _draw_glowing_border(self, pulse):
        W, H = self.width, self.height
        
        # Optimize segment calculation by caching
        if self._cached_segments is None or self._cached_w != W or self._cached_h != H:
            segments = []
            num_segments_x = 32
            num_segments_y = 18
            
            # 1. Top Edge
            for i in range(num_segments_x):
                x1 = (i / num_segments_x) * W
                x2 = ((i + 1) / num_segments_x) * W
                segments.append((x1, 0, x2, 0, "top"))
                
            # 2. Right Edge
            for i in range(num_segments_y):
                y1 = (i / num_segments_y) * H
                y2 = ((i + 1) / num_segments_y) * H
                segments.append((W, y1, W, y2, "right"))
                
            # 3. Bottom Edge (right to left)
            for i in range(num_segments_x):
                x1 = (1 - i / num_segments_x) * W
                x2 = (1 - (i + 1) / num_segments_x) * W
                segments.append((x1, H, x2, H, "bottom"))
                
            # 4. Left Edge (bottom to top)
            for i in range(num_segments_y):
                y1 = (1 - i / num_segments_y) * H
                y2 = ((i + 1) / num_segments_y) * H
                segments.append((0, y1, 0, y2, "left"))
                
            self._cached_segments = segments
            self._cached_w = W
            self._cached_h = H
            
        segments = self._cached_segments
        total_segs = len(segments)
        
        # Dynamically set border width, frequency, and colors based on assistant state
        if self.state == "wakeword_detected":
            base_thick = 11.0 * pulse
            freq = 2.5
        elif self.state == "listening":
            base_thick = (7.0 + self.current_amplitude * 22.0) * pulse
            freq = 1.2
        elif self.state == "thinking" or self.state == "processing":
            base_thick = 10.0 * pulse
            freq = 3.0
        elif self.state == "speaking":
            base_thick = (8.0 + self.current_amplitude * 16.0) * pulse
            freq = 1.5
        elif self.state == "executing" or self.intelligence_active:
            base_thick = 12.0 * pulse
            freq = 2.0
        elif self.state == "error":
            base_thick = 12.0 * pulse
            freq = 3.0
        else:
            base_thick = self.border_width * pulse
            freq = 1.0
            
        for idx, (x1, y1, x2, y2, edge) in enumerate(segments):
            # Compute traveling wave factor (clockwise movement with minus sign)
            t = (idx / total_segs * freq - self.phase) * 2 * math.pi
            val = (math.sin(t) + 1) / 2
            
            # Select color palette based on assistant state
            if self.state == "wakeword_detected":
                # Glow/Pulse bright Cyan & Golden amber
                wave_val = (math.sin(idx / total_segs * 2 * math.pi - self.phase) + 1) / 2
                hue = 0.08 + wave_val * 0.06
            elif self.state == "listening":
                # Calm Cyan & Royal Blue
                wave_val = (math.sin(idx / total_segs * 2 * math.pi - self.phase) + 1) / 2
                hue = 0.50 + wave_val * 0.15
            elif self.state == "thinking" or self.state == "processing":
                # Purple & Magenta shifting
                wave_val = (math.sin(idx / total_segs * 3 * math.pi - self.phase * 1.5) + 1) / 2
                hue = 0.70 + wave_val * 0.15
            elif self.state == "executing":
                # Active Ocean Teal & Blue
                wave_val = (math.sin(idx / total_segs * 2 * math.pi - self.phase * 2.0) + 1) / 2
                hue = 0.48 + wave_val * 0.12
            elif self.state == "speaking":
                # Warm Coral / Siri gold wave
                wave_val = (math.sin(idx / total_segs * 1.5 * math.pi - self.phase) + 1) / 2
                hue = 0.0 + wave_val * 0.09
            elif self.state == "error":
                # Alert Red
                wave_val = (math.sin(idx / total_segs * 2 * math.pi - self.phase * 3.0) + 1) / 2
                hue = 0.98 + wave_val * 0.02
            else:
                hue = 0.55 + val * 0.35
            
            # Generate primary color RGB values
            r, g, b = colorsys.hsv_to_rgb(hue, 0.92, 0.98)
            
            # Draw layers (5 layers for a beautiful neon gradient glow)
            w1 = base_thick * 6.5
            c1 = self._get_glow_color(r, g, b, 0.07)
            ox1, oy1, ox2, oy2 = self._get_offset_coords(x1, y1, x2, y2, edge, w1, W, H)
            self.canvas.create_line(ox1, oy1, ox2, oy2, fill=c1, width=w1, capstyle="round")
            
            w2 = base_thick * 3.8
            c2 = self._get_glow_color(r, g, b, 0.16)
            ox1, oy1, ox2, oy2 = self._get_offset_coords(x1, y1, x2, y2, edge, w2, W, H)
            self.canvas.create_line(ox1, oy1, ox2, oy2, fill=c2, width=w2, capstyle="round")
            
            w3 = base_thick * 1.9
            c3 = self._get_glow_color(r, g, b, 0.40)
            ox1, oy1, ox2, oy2 = self._get_offset_coords(x1, y1, x2, y2, edge, w3, W, H)
            self.canvas.create_line(ox1, oy1, ox2, oy2, fill=c3, width=w3, capstyle="round")
            
            w4 = base_thick
            c4 = self._get_glow_color(r, g, b, 0.95)
            ox1, oy1, ox2, oy2 = self._get_offset_coords(x1, y1, x2, y2, edge, w4, W, H)
            self.canvas.create_line(ox1, oy1, ox2, oy2, fill=c4, width=w4, capstyle="round")
            
            w5 = max(1.5, base_thick * 0.22)
            ox1, oy1, ox2, oy2 = self._get_offset_coords(x1, y1, x2, y2, edge, w5, W, H)
            self.canvas.create_line(ox1, oy1, ox2, oy2, fill="#ffffff", width=w5, capstyle="round")

    def _get_offset_coords(self, x1, y1, x2, y2, edge, thickness, W, H):
        inset = thickness / 2
        ox1, oy1, ox2, oy2 = x1, y1, x2, y2
        if edge == "top":
            oy1 = oy2 = inset
        elif edge == "right":
            ox1 = ox2 = W - inset
        elif edge == "bottom":
            oy1 = oy2 = H - inset
        elif edge == "left":
            ox1 = ox2 = inset
        return ox1, oy1, ox2, oy2

    def _start_mic_listener(self):
        self.mic_thread = threading.Thread(target=self._mic_loop, name="OverlayMicListener", daemon=True)
        self.mic_thread.start()

    def _mic_loop(self):
        if os.name != 'nt':
            return
        try:
            import pyaudio
            import numpy as np
            
            p = pyaudio.PyAudio()
            # Open default microphone stream (16kHz, mono, shared mode)
            stream = p.open(
                format=pyaudio.paInt16,
                channels=1,
                rate=16000,
                input=True,
                frames_per_buffer=1024
            )
            logger.info("Overlay real-time microphone energy monitor started.")
            while self.running:
                if self.state == "listening" and self.user_interaction_active:
                    try:
                        data = stream.read(1024, exception_on_overflow=False)
                        audio_data = np.frombuffer(data, dtype=np.int16)
                        # Compute Root Mean Square (RMS) amplitude
                        rms = np.sqrt(np.mean(audio_data.astype(np.float32)**2))
                        # Scale factor (adjusted for normal vocal volume)
                        self.audio_amplitude = min(1.0, rms / 1800.0)
                    except Exception:
                        self.audio_amplitude = 0.0
                        time.sleep(0.02)
                else:
                    self.audio_amplitude = 0.0
                    time.sleep(0.05)
            
            stream.stop_stream()
            stream.close()
            p.terminate()
        except Exception as e:
            logger.warning("Could not initialize real-time audio monitor (device busy or locked). Using high-fidelity procedural fallback. Error: %s", e)
            # Procedural fallback loop
            while self.running:
                if self.state == "listening" and self.user_interaction_active:
                    t = time.time()
                    # Generate procedural organic voice-cadence waveform
                    simulated_amp = abs(math.sin(t * 3.8) * math.cos(t * 1.6))
                    self.audio_amplitude = max(0.08, min(0.85, simulated_amp))
                else:
                    self.audio_amplitude = 0.0
                time.sleep(0.04)

