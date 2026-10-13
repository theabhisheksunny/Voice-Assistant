"""Visual Overlay - transparent click-through screen boundary glow (Siri-like)."""
import tkinter as tk
import threading
import time
import math
import os
import logging
import queue

logger = logging.getLogger(__name__)


class VisualOverlay:
    def __init__(self):
        self.state = "idle"  # idle (sleeping), wakeword, listening, thinking, speaking, interrupted, error
        self.intelligence_active = False
        self.user_interaction_active = False
        self.root = None
        self.canvas = None
        self.running = True
        self.phase = 0.0
        self.width = 0
        self.height = 0
        self.queue = queue.Queue()
        self.audio_amplitude = 0.0
        self.current_amplitude = 0.0
        self._state_start_time = time.time()
        self.visibility_factor = 0.0
        
        # Color transition values
        self.prev_color_rgb = (1, 1, 1)
        self.target_color_rgb = (6, 182, 212)
        self.current_color_rgb = (1, 1, 1)
        self.transition_start_time = time.time()
        
        # Synchronized parallel light ribbons (Siri / reference style).
        # Every layer follows the SAME master wave shape and only differs in how
        # far it floats inward ("depth"), its thickness and its opacity. Because
        # they share one wave, they flow parallel and perfectly in sync — like
        # smooth silk ribbons — instead of scattering. No per-layer frequency or
        # direction divergence, and no pure-white core line.
        self.LAYERS = [
            # Soft outer bloom -> bright inner core. depth = inward offset in px.
            # Slim band that hugs the border tightly (reference look).
            {"width": 16.0, "opacity": 0.08, "depth": 24.0, "bright": 0.70},
            {"width": 12.0, "opacity": 0.14, "depth": 21.0, "bright": 0.80},
            {"width": 9.0,  "opacity": 0.22, "depth": 18.0, "bright": 0.88},
            {"width": 6.0,  "opacity": 0.34, "depth": 16.0, "bright": 0.96},
            {"width": 4.0,  "opacity": 0.52, "depth": 14.0, "bright": 1.06},
            {"width": 2.5,  "opacity": 0.72, "depth": 12.0, "bright": 1.16},
            {"width": 1.3,  "opacity": 0.92, "depth": 11.0, "bright": 1.28},
        ]
        
        self._start_mic_listener()
        self.thread = threading.Thread(target=self._run, name="BabyOverlay", daemon=True)
        self.thread.start()

    def set_state(self, state):
        self.queue.put(("state", state))

    def _get_gradient_color(self, state, index):
        # Smooth, full-spectrum traveling gradient (reference silk-ribbon look):
        # blue -> cyan -> teal -> violet -> magenta -> pink -> orange and back to
        # blue, forming a seamless closed loop so the colors blend continuously
        # around the whole border with no hard seams.
        if state == "error":
            # Keep errors clearly red/crimson.
            colors = [(244, 63, 94), (190, 24, 74), (239, 68, 68), (219, 39, 119)]
        elif state == "interrupted":
            # Warm amber/orange alert spectrum.
            colors = [(245, 158, 11), (234, 88, 12), (251, 191, 36), (239, 68, 68)]
        else:
            # Vibrant premium spectrum used for idle/wakeword/listening/thinking/speaking.
            colors = [
                (56, 128, 255),   # blue
                (34, 211, 238),   # cyan
                (45, 212, 191),   # teal
                (139, 92, 246),   # violet
                (217, 70, 239),   # magenta
                (244, 114, 182),  # pink
                (251, 146, 60),   # orange
            ]

        n = len(colors)
        # Closed loop: wrap back to the first color smoothly.
        val = (index % 1.0) * n
        idx1 = int(val) % n
        idx2 = (idx1 + 1) % n
        t = val - int(val)
        # Smoothstep for softer blends between stops.
        t = t * t * (3.0 - 2.0 * t)

        c1 = colors[idx1]
        c2 = colors[idx2]

        r = int(c1[0] + t * (c2[0] - c1[0]))
        g = int(c1[1] + t * (c2[1] - c1[1]))
        b = int(c1[2] + t * (c2[2] - c1[2]))

        return (r, g, b)

    def _change_state(self, state):
        # Map equivalent state names
        state_mapped = state.lower().strip()
        if state_mapped == "sleeping":
            state_mapped = "idle"
        elif state_mapped == "wakeword_detected":
            state_mapped = "wakeword"
        elif state_mapped == "processing":
            state_mapped = "thinking"
            
        if self.state == state_mapped:
            return
            
        logger.info("Visual overlay state change: %s -> %s", self.state, state_mapped)
        
        # Color crossfade initialization
        self.prev_color_rgb = getattr(self, "current_color_rgb", (14, 165, 233))
        # Use starting color in gradient for solid reference
        self.target_color_rgb = self._get_gradient_color(state_mapped, 0.0)
        self.transition_start_time = time.time()
        
        self.state = state_mapped
        self._state_start_time = time.time()
        
        # Lift and reinforce topmost
        if self.root:
            try:
                self.root.lift()
                self.root.attributes("-topmost", True)
            except Exception:
                pass

    def set_intelligence_active(self, active):
        self.queue.put(("intelligence", active))

    def _change_intelligence(self, active):
        if self.intelligence_active == active:
            return
        logger.info("Visual overlay intelligence active: %s -> %s", self.intelligence_active, active)
        self.intelligence_active = active
        
        if self.root:
            try:
                self.root.lift()
                self.root.attributes("-topmost", True)
            except Exception:
                pass

    def set_user_interaction_active(self, active):
        self.queue.put(("user_interaction", active))

    def _change_user_interaction(self, active):
        if self.user_interaction_active == active:
            return
        logger.info("Visual overlay user interaction active: %s -> %s", self.user_interaction_active, active)
        self.user_interaction_active = active
        
        if active and self.root:
            try:
                self.root.lift()
                self.root.attributes("-topmost", True)
            except Exception:
                pass

    def stop(self):
        self.running = False
        self.queue.put(("stop", None))
        if self.root:
            try:
                self.root.after(0, self._destroy_root)
            except Exception:
                logger.exception("Failed to schedule overlay shutdown.")

    def _destroy_root(self):
        if self.root:
            try:
                self.root.destroy()
            except Exception:
                logger.exception("Failed to destroy overlay root.")

    def _check_queue(self):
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
                    self._destroy_root()
                    return
                self.queue.task_done()
        except queue.Empty:
            pass
        
        if self.running and self.root:
            try:
                self.root.after(50, self._check_queue)
            except Exception:
                pass

    def _get_active_monitor_bounds(self):
        # Default fallback (Primary monitor)
        w = self.root.winfo_screenwidth()
        h = self.root.winfo_screenheight()
        left, top, right, bottom = 0, 0, w, h
        
        if os.name == 'nt':
            try:
                import ctypes
                class POINT(ctypes.Structure):
                    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
                
                class RECT(ctypes.Structure):
                    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]
                
                class MONITORINFO(ctypes.Structure):
                    _fields_ = [
                        ("cbSize", ctypes.c_ulong),
                        ("rcMonitor", RECT),
                        ("rcWork", RECT),
                        ("dwFlags", ctypes.c_ulong)
                    ]
                
                pt = POINT()
                if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
                    # MONITOR_DEFAULTTONEAREST = 2
                    hMonitor = ctypes.windll.user32.MonitorFromPoint(pt, 2)
                    if hMonitor:
                        mi = MONITORINFO()
                        mi.cbSize = ctypes.sizeof(MONITORINFO)
                        if ctypes.windll.user32.GetMonitorInfoW(hMonitor, ctypes.byref(mi)):
                            r = mi.rcMonitor
                            left, top, right, bottom = r.left, r.top, r.right, r.bottom
            except Exception:
                pass
                
        return left, top, right - left, bottom - top

    def _run(self):
        try:
            self.root = tk.Tk()
            self.root.title("Baby Visual Overlay")
            
            # Configure borderless window
            self.root.overrideredirect(True)
            self.root.attributes("-topmost", True)
            
            # Get initial monitor bounds and center bottom-docked window geometry
            left, top, w, h = self._get_active_monitor_bounds()
            self.width = w
            self.height = h
            self.root.geometry(f"{w}x{h}+{left}+{top}")
            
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
            # Find the top-level window parent
            toplevel_hwnd = ctypes.windll.user32.GetAncestor(hwnd, GA_ROOT)
            if not toplevel_hwnd:
                toplevel_hwnd = hwnd
                
            style = ctypes.windll.user32.GetWindowLongW(toplevel_hwnd, GWL_EXSTYLE)
            new_style = style | WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_NOACTIVATE | WS_EX_TOPMOST
            ctypes.windll.user32.SetWindowLongW(toplevel_hwnd, GWL_EXSTYLE, new_style)
            
            # Force apply changes
            ctypes.windll.user32.SetWindowPos(
                toplevel_hwnd, -1, 0, 0, 0, 0,
                0x0002 | 0x0001 | 0x0010 | 0x0040 | 0x0020
            )
            logger.info("Successfully applied click-through and non-focusable styles to top-level HWND: %s", toplevel_hwnd)
        except Exception:
            logger.exception("Failed to apply native win32 styles to overlay.")

    def _blend_color(self, base_rgb, opacity, is_specular=False):
        if is_specular:
            r_fg, g_fg, b_fg = 255, 255, 255  # Specular highlight is pure white
        else:
            r_fg, g_fg, b_fg = base_rgb
            
        # Off-black transparent key background (#010101)
        r_bg, g_bg, b_bg = 1, 1, 1
        
        r = int(r_bg + opacity * (r_fg - r_bg))
        g = int(g_bg + opacity * (g_fg - g_bg))
        b = int(b_bg + opacity * (b_fg - b_bg))
        
        # Clamp values
        r = max(0, min(255, r))
        g = max(0, min(255, g))
        b = max(0, min(255, b))
        
        return f"#{r:02x}{g:02x}{b:02x}"

    def _animate(self):
        if not self.running:
            return
            
        try:
            # Smoothly decay amplitude
            self.current_amplitude = getattr(self, "current_amplitude", 0.0) * 0.85 + getattr(self, "audio_amplitude", 0.0) * 0.15
            
            # Speak state procedural syllable envelope simulation
            if self.state == "speaking":
                t = time.time()
                envelope = abs(math.sin(t * 6.5) * math.cos(t * 2.3)) + 0.12 * math.sin(t * 18.0)
                envelope = max(0.05, min(1.0, envelope))
                self.current_amplitude = self.current_amplitude * 0.65 + envelope * 0.35

            # Bug Fix: Overlay is active for any non-idle state or intelligence session
            active = (self.state != "idle" or self.intelligence_active)
            
            # Visibility Factor: Interpolate visibility over 250ms crossfade
            target_visibility = 1.0 if active else 0.0
            v_decay = 0.15  # Decay coefficient
            self.visibility_factor = self.visibility_factor * (1.0 - v_decay) + target_visibility * v_decay
            if abs(self.visibility_factor - target_visibility) < 0.01:
                self.visibility_factor = target_visibility
            
            # Spatial Snapping: Snap geometry to the active monitor where the mouse cursor resides
            left, top, w, h = self._get_active_monitor_bounds()
            
            # Dynamically move the overlay window if active monitor has changed
            radius = 36
            if (self.width != w or self.height != h or 
                getattr(self, "_last_left", None) != left or getattr(self, "_last_top", None) != top or
                not hasattr(self, "base_path")):
                self.width = w
                self.height = h
                self._last_left = left
                self._last_top = top
                self.root.geometry(f"{w}x{h}+{left}+{top}")
                self.canvas.config(width=w, height=h)
                self.base_path = self._build_base_path(w, h, radius=radius)
            
            self.canvas.delete("all")
            
            if self.visibility_factor > 0.0:
                now = time.time()
                self.phase += 0.03  # Slower drift phase for iOS Siri style calm motion
                
                # Determine state colors and base line thickness (even, soft, non-flashy OS assistant style)
                amp_scale = 1.0
                opacity_scale = 1.0
                width_scale = 1.0
                
                # 250ms Smooth color transition crossfade
                elapsed = now - getattr(self, "transition_start_time", now)
                duration = 0.250
                if elapsed >= duration:
                    self.current_color_rgb = getattr(self, "target_color_rgb", (14, 165, 233))
                else:
                    pct = elapsed / duration
                    pct_eased = pct * pct * (3.0 - 2.0 * pct)  # Smoothstep
                    prev = getattr(self, "prev_color_rgb", (14, 165, 233))
                    target = getattr(self, "target_color_rgb", (14, 165, 233))
                    
                    r = prev[0] + (target[0] - prev[0]) * pct_eased
                    g = prev[1] + (target[1] - prev[1]) * pct_eased
                    b = prev[2] + (target[2] - prev[2]) * pct_eased
                    self.current_color_rgb = (r, g, b)
                
                if self.state == "wakeword":
                    progress = min(1.0, (now - self._state_start_time) / 0.8)  # 800ms activation
                    amp_scale = 0.75 + 0.4 * math.sin(progress * math.pi)
                    opacity_scale = progress
                    if progress >= 1.0:
                        self.state = "listening"
                        self._state_start_time = now
                        
                elif self.state == "listening":
                    breath = 0.05 * math.sin(now * 1.5)
                    # Calm motion driven amplitude/thickness updates
                    amp_scale = 0.95 + breath + self.current_amplitude * 0.45
                    width_scale = 1.0 + self.current_amplitude * 0.4
                    opacity_scale = 0.95 + self.current_amplitude * 0.05
                    
                elif self.state == "thinking":
                    # Movement slows dramatically, internal circulating feel
                    amp_scale = 0.85 + 0.08 * math.sin(now * 0.6)
                    opacity_scale = 0.9
                    
                elif self.state == "speaking":
                    amp_scale = 0.95 + self.current_amplitude * 0.35
                    width_scale = 1.0 + self.current_amplitude * 0.3
                    opacity_scale = 1.0
                    
                elif self.state == "interrupted":
                    progress = min(1.0, (now - self._state_start_time) / 0.6)
                    amp_scale = 1.0 + 0.3 * math.sin(progress * math.pi)
                    opacity_scale = 1.0 - progress * 0.3
                    if progress >= 1.0:
                        self.state = "listening"
                        self._state_start_time = now
                        
                elif self.state == "error":
                    # Soft Red slow breathing illumination
                    breathe = (math.sin(now * 1.2) + 1.0) / 2.0
                    amp_scale = 0.9 + breathe * 0.15
                    opacity_scale = 0.7 + breathe * 0.3
                
                # Shared master wave amplitude for ALL ribbons so they move in
                # sync. Gentle ripple suited to the slim border-hugging band.
                master_amp = 6.0 * amp_scale

                # The whole gradient drifts slowly around the border so colors stay
                # blended and synchronized across every ribbon.
                color_drift = self.phase * 0.05

                # Draw synchronized parallel ribbons from soft outer bloom inward.
                for idx, layer in enumerate(self.LAYERS):
                    width = layer["width"] * width_scale
                    op = layer["opacity"] * opacity_scale * self.visibility_factor
                    op = max(0.0, min(1.0, op))

                    # All layers share the same wave shape; only depth differs.
                    points = self._get_wave_path_points_list(
                        base_path=self.base_path,
                        depth=layer["depth"],
                        amplitude=master_amp,
                        phase=self.phase,
                    )

                    bright = layer.get("bright", 1.0)

                    # Draw continuous multicolored segments along the ribbon.
                    for i in range(len(points) - 1):
                        x1, y1, s1 = points[i]
                        x2, y2, s2 = points[i + 1]

                        # Smooth full-spectrum color following perimeter position,
                        # drifting slowly and identically for every layer -> the
                        # colors line up across ribbons instead of scattering.
                        color_index = (s1 + color_drift) % 1.0
                        base_rgb = self._get_gradient_color(self.state, color_index)

                        # Inner cores are brighter tints of the SAME gradient color
                        # (no harsh white line). bright > 1 lightens toward white.
                        if bright > 1.0:
                            lighten = min(1.0, (bright - 1.0))
                            r = base_rgb[0] + (255 - base_rgb[0]) * lighten
                            g = base_rgb[1] + (255 - base_rgb[1]) * lighten
                            b = base_rgb[2] + (255 - base_rgb[2]) * lighten
                            tinted = (r, g, b)
                        else:
                            tinted = (base_rgb[0] * bright, base_rgb[1] * bright, base_rgb[2] * bright)

                        color = self._blend_color(tinted, op, is_specular=False)

                        self.canvas.create_line(x1, y1, x2, y2, fill=color, width=width, joinstyle="round", capstyle="round")
                
                # Active 60 FPS animation schedule (~16.6ms)
                if self.running and self.root:
                    self.root.after(16, self._animate)
            else:
                # Sleeping State: Absolutely no border, no outline, no glow, no waveform.
                # Canvas is cleared and window remains 100% transparent and click-through.
                self.canvas.delete("all")
                # Check queue/active state at lower rate (10 FPS) when inactive to save CPU
                if self.running and self.root:
                    self.root.after(100, self._animate)
                
        except Exception:
            logger.exception("Overlay animation frame render failed.")
            if self.running and self.root:
                try:
                    self.root.after(16, self._animate)
                except Exception:
                    pass

    def _build_base_path(self, w, h, radius):
        # Generate clean loop coordinates of the rounded rectangle perimeter
        # Optimized to 85 steps to maintain fluid curves and high-performance segment drawing
        raw_points = []
        r = radius
        r = min(r, w // 2, h // 2)
        
        # Centers
        c_tr = (w - r, r)
        c_br = (w - r, h - r)
        c_bl = (r, h - r)
        c_tl = (r, r)
        
        # Steps — higher corner resolution removes any faceting so the thicker
        # glow flows seamlessly around rounded corners with no gaps or sharp edges.
        steps_edge = 17
        steps_corner = 10
        
        # 1. Top Edge: from x = r to w - r, y = 0
        for i in range(steps_edge):
            pct = i / steps_edge
            x = r + (w - 2*r) * pct
            raw_points.append((x, 0.0, 0.0, 1.0, self._edge_ramp(pct)))
            
        # 2. Top-Right Corner: Arc from pi/2 down to 0
        for i in range(steps_corner):
            pct = i / steps_corner
            theta = math.pi / 2 - (math.pi / 2) * pct
            x = c_tr[0] + r * math.cos(theta)
            y = c_tr[1] - r * math.sin(theta)
            raw_points.append((x, y, -math.cos(theta), math.sin(theta), 0.0))
            
        # 3. Right Edge: from y = r to h - r, x = w
        for i in range(steps_edge):
            pct = i / steps_edge
            y = r + (h - 2*r) * pct
            raw_points.append((w, y, -1.0, 0.0, self._edge_ramp(pct)))
            
        # 4. Bottom-Right Corner: Arc from 0 down to -pi/2
        for i in range(steps_corner):
            pct = i / steps_corner
            theta = 0.0 - (math.pi / 2) * pct
            x = c_br[0] + r * math.cos(theta)
            y = c_br[1] - r * math.sin(theta)
            raw_points.append((x, y, -math.cos(theta), math.sin(theta), 0.0))
            
        # 5. Bottom Edge: from x = w - r down to r, y = h
        for i in range(steps_edge):
            pct = i / steps_edge
            x = w - r - (w - 2*r) * pct
            raw_points.append((x, h, 0.0, -1.0, self._edge_ramp(pct)))
            
        # 6. Bottom-Left Corner: Arc from -pi/2 down to -pi
        for i in range(steps_corner):
            pct = i / steps_corner
            theta = -math.pi / 2 - (math.pi / 2) * pct
            x = c_bl[0] + r * math.cos(theta)
            y = c_bl[1] - r * math.sin(theta)
            raw_points.append((x, y, -math.cos(theta), math.sin(theta), 0.0))
            
        # 7. Left Edge: from y = h - r down to r, x = 0
        for i in range(steps_edge):
            pct = i / steps_edge
            y = h - r - (h - 2*r) * pct
            raw_points.append((0.0, y, 1.0, 0.0, self._edge_ramp(pct)))
            
        # 8. Top-Left Corner: Arc from -pi down to -1.5*pi
        for i in range(steps_corner):
            pct = i / steps_corner
            theta = -math.pi - (math.pi / 2) * pct
            x = c_tl[0] + r * math.cos(theta)
            y = c_tl[1] - r * math.sin(theta)
            raw_points.append((x, y, -math.cos(theta), math.sin(theta), 0.0))
            
        # Add the first point to close the loop
        raw_points.append(raw_points[0])
        
        # Build path with s ratio (relative distance) for wave mapping continuity
        total_pts = len(raw_points)
        path = []
        for idx, (x, y, nx, ny, ef) in enumerate(raw_points):
            s = idx / (total_pts - 1)
            path.append((x, y, nx, ny, s, ef))
            
        return path

    @staticmethod
    def _edge_ramp(pct):
        """Smoothly ramp the wave in from 0 at the start/end of a straight edge
        (next to a corner) up to 1 in the middle, so the wave fades to nothing at
        the corners and the light stays locked tight to the rounded corners."""
        # Distance from the nearest edge end (0..0.5).
        d = min(pct, 1.0 - pct)
        ramp = min(1.0, d / 0.22)  # fully ramped by ~22% in from each corner
        # Smoothstep for a soft transition.
        return ramp * ramp * (3.0 - 2.0 * ramp)

    def _get_wave_path_points_list(self, base_path, depth, amplitude, phase):
        """Offset the perimeter inward by `depth` plus one SHARED master wave.

        All layers call this with the same wave parameters (only `depth` differs),
        so every ribbon undulates with the identical shape and flows in sync and
        parallel — the smooth silk-ribbon look from the reference. The wave is
        low-frequency with long, lazy swells rather than jittery high frequency.
        """
        points = []
        for x, y, nx, ny, s, ef in base_path:
            spatial_theta = s * 2 * math.pi

            # Shared master waveform: two low harmonics for gentle, organic swell.
            # Same for every layer -> perfectly synchronized parallel ribbons.
            wave = (
                math.sin(spatial_theta * 3.0 + phase) * 0.70
                + math.sin(spatial_theta * 5.0 - phase * 0.6) * 0.30
            )
            # ef (edge factor) tapers the wave to 0 at the corners so the ribbons
            # stay locked tight to the rounded corners and the border.
            offset_val = depth + wave * amplitude * ef
            if offset_val < 2.0:
                offset_val = 2.0

            px = x + nx * offset_val
            py = y + ny * offset_val
            points.append((px, py, s))

        return points

    def _start_mic_listener(self):
        self.mic_thread = threading.Thread(target=self._mic_loop, name="OverlayMicListener", daemon=True)
        self.mic_thread.start()

    def _mic_loop(self):
        if os.name != 'nt':
            return

        from src.config.settings import ENABLE_AUDIO_GESTURES

        # If audio gestures are not enabled, immediately go to procedural fallback
        if not ENABLE_AUDIO_GESTURES:
            logger.info("Overlay microphone monitor disabled via settings. Using procedural fallback.")
            self._run_procedural_fallback()
            return

        # If enabled, run with dynamic open/close pyaudio stream
        try:
            import pyaudio
            import numpy as np

            p = pyaudio.PyAudio()
            stream = None
            logger.info("Overlay real-time microphone energy monitor initialized (dynamic mode).")
            try:
                while self.running:
                    if self.state == "listening" and self.user_interaction_active:
                        try:
                            if stream is None:
                                stream = p.open(
                                    format=pyaudio.paInt16,
                                    channels=1,
                                    rate=16000,
                                    input=True,
                                    frames_per_buffer=1024
                                )
                            data = stream.read(1024, exception_on_overflow=False)
                            audio_data = np.frombuffer(data, dtype=np.int16)
                            # Compute Root Mean Square (RMS) amplitude
                            rms = np.sqrt(np.mean(audio_data.astype(np.float32)**2))
                            # Scale factor (adjusted for normal vocal volume)
                            self.audio_amplitude = min(1.0, rms / 1800.0)
                        except Exception:
                            self.audio_amplitude = 0.0
                            if stream:
                                try:
                                    stream.stop_stream()
                                    stream.close()
                                except Exception:
                                    pass
                                stream = None
                            time.sleep(0.05)
                    else:
                        self.audio_amplitude = 0.0
                        if stream:
                            try:
                                stream.stop_stream()
                                stream.close()
                            except Exception:
                                pass
                            stream = None
                        time.sleep(0.05)
            finally:
                if stream:
                    try:
                        stream.stop_stream()
                        stream.close()
                    except Exception:
                        pass
                try:
                    p.terminate()
                except Exception:
                    pass
        except Exception as e:
            logger.warning("Could not initialize real-time audio monitor. Using high-fidelity procedural fallback. Error: %s", e)
            self._run_procedural_fallback()

    def _run_procedural_fallback(self):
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
