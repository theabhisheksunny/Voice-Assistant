"""Command Router - dispatches voice commands to handlers via the agentic control plane."""
import time
import logging
import inspect
from src.execution.capabilities.apps import handle_app
from src.execution.capabilities.browser import handle_website, play, search, browse, maps, news, translate, fallback
from src.execution.capabilities.knowledge import answer_knowledge, is_knowledge_query
from src.execution.capabilities.system import SystemHandler
from src.execution.capabilities.automation import AutoHandler
from src.execution.capabilities.personality import PersonalityHandler

from src.execution.router.registry import CapabilityRegistry
from src.execution.router.policy import PolicyEngine
from src.system.permissions.authorization import AuthorizationManager
from src.cognition.planner.planner import TaskPlanner
from src.cognition.context.context import ContextManager
from src.execution.verification.verification import VerificationEngine
from src.execution.recovery.recovery import RecoveryEngine
from src.telemetry.audit.audit import AuditLogger
from src.execution.router.gatekeeper import RiskGatekeeper
from src.system.permissions.locks import ResourceLockManager

logger = logging.getLogger(__name__)


class CommandRouter:
    def __init__(self, speech):
        self.speech = speech
        
        # Core Governance Plane Skeletons
        self.audit = AuditLogger()
        self.context = ContextManager()
        self.policy = PolicyEngine()
        self.auth = AuthorizationManager()
        self.registry = CapabilityRegistry()
        self.locks = ResourceLockManager()
        self.verification = VerificationEngine()
        self.recovery = RecoveryEngine()
        self.planner = TaskPlanner(registry=self.registry)
        self.gatekeeper = RiskGatekeeper(speech=self.speech)

        # Legacy Handlers
        self.sys = SystemHandler(speech)
        self.auto = AutoHandler(speech)
        self.fun = PersonalityHandler(speech)

        # Register capabilities into the Registry
        self._register_all_capabilities()

    def _register_all_capabilities(self):
        """Registers all handlers into the central capability registry with metadata schemas."""
        # System Handler Capabilities
        self.registry.register("tell_time", self.sys.tell_time, {"risk_tier": "Low"})
        self.registry.register("tell_day", self.sys.tell_day, {"risk_tier": "Low"})
        self.registry.register("tell_date", self.sys.tell_date, {"risk_tier": "Low"})
        self.registry.register("weather", self.sys.weather, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        self.registry.register("screenshot", self.sys.screenshot, {"risk_tier": "Low"})
        self.registry.register("shutdown", self.sys.shutdown, {"risk_tier": "High", "required_autonomy": "assisted"})
        self.registry.register("restart", self.sys.restart, {"risk_tier": "High", "required_autonomy": "assisted"})
        self.registry.register("cancel_shutdown", self.sys.cancel_shutdown, {"risk_tier": "Medium"})
        self.registry.register("lock_screen", self.sys.lock, {"risk_tier": "Low"})
        self.registry.register("sleep_system", self.sys.sleep, {"risk_tier": "Medium"})
        self.registry.register("hibernate_system", self.sys.hibernate, {"risk_tier": "Medium"})
        self.registry.register("logoff_system", self.sys.logoff, {"risk_tier": "Medium"})
        self.registry.register("toggle_mute", self.sys.toggle_mute, {"risk_tier": "Low"})
        self.registry.register("volume_up", self.sys.vol_up, {"risk_tier": "Low"})
        self.registry.register("volume_down", self.sys.vol_down, {"risk_tier": "Low"})
        self.registry.register("volume_max", self.sys.vol_max, {"risk_tier": "Medium"})
        self.registry.register("brightness_up", self.sys.bright_up, {"risk_tier": "Low"})
        self.registry.register("brightness_down", self.sys.bright_down, {"risk_tier": "Low"})
        self.registry.register("battery_status", self.sys.battery, {"risk_tier": "Low"})
        self.registry.register("system_status", self.sys.status, {"risk_tier": "Low"})
        self.registry.register("disk_space", self.sys.disk, {"risk_tier": "Low"})
        self.registry.register("ip_address", self.sys.ip, {"risk_tier": "Low"})
        self.registry.register("system_uptime", self.sys.uptime, {"risk_tier": "Low"})
        self.registry.register("wifi_off", self.sys.wifi_off, {"risk_tier": "Medium"})
        self.registry.register("wifi_on", self.sys.wifi_on, {"risk_tier": "Medium"})
        self.registry.register("bluetooth", self.sys.bluetooth, {"risk_tier": "Low"})
        self.registry.register("kill_process", self.sys.kill, {"risk_tier": "High", "parameters": {"cmd": "string"}})
        self.registry.register("empty_recycle_bin", self.sys.empty_bin, {"risk_tier": "Medium"})
        self.registry.register("calculate", self.sys.calculate, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        self.registry.register("set_timer", self.sys.set_timer, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        self.registry.register("take_note", self.sys.take_note, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        self.registry.register("read_notes", self.sys.read_notes, {"risk_tier": "Low"})
        self.registry.register("clear_notes", self.sys.clear_notes, {"risk_tier": "Medium"})

        # Automation Handler Capabilities
        self.registry.register("media_toggle", self.auto.media_toggle, {"risk_tier": "Low"})
        self.registry.register("media_next", self.auto.media_next, {"risk_tier": "Low"})
        self.registry.register("media_prev", self.auto.media_prev, {"risk_tier": "Low"})
        self.registry.register("minimize_all", self.auto.min_all, {"risk_tier": "Low"})
        self.registry.register("minimize_window", self.auto.minimize, {"risk_tier": "Low"})
        self.registry.register("maximize_window", self.auto.maximize, {"risk_tier": "Low"})
        self.registry.register("close_window", self.auto.close_win, {"risk_tier": "Low"})
        self.registry.register("switch_window", self.auto.switch_win, {"risk_tier": "Low"})
        self.registry.register("show_desktop", self.auto.desktop, {"risk_tier": "Low"})
        self.registry.register("snap_left", self.auto.snap_left, {"risk_tier": "Low"})
        self.registry.register("snap_right", self.auto.snap_right, {"risk_tier": "Low"})
        self.registry.register("fullscreen", self.auto.fullscreen, {"risk_tier": "Low"})
        self.registry.register("type_text", self.auto.type_text, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        self.registry.register("press_enter", self.auto.enter, {"risk_tier": "Low"})
        self.registry.register("press_escape", self.auto.escape, {"risk_tier": "Low"})
        self.registry.register("shortcut", self.auto.shortcut, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        self.registry.register("copy", self.auto.copy, {"risk_tier": "Low"})
        self.registry.register("paste", self.auto.paste, {"risk_tier": "Low"})
        self.registry.register("open_folder", self.auto.open_folder, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        self.registry.register("open_folder_cmd", self.auto.open_folder_cmd, {"risk_tier": "Low", "parameters": {"cmd": "string"}})

        # Personality Handler Capabilities
        self.registry.register("joke", self.fun.joke, {"risk_tier": "Low"})
        self.registry.register("intro", self.fun.intro, {"risk_tier": "Low"})
        self.registry.register("how_are_you", self.fun.how_are_you, {"risk_tier": "Low"})
        self.registry.register("thanks", self.fun.thanks, {"risk_tier": "Low"})
        self.registry.register("greet_time", self.fun.greet_time, {"risk_tier": "Low"})
        self.registry.register("capabilities", self.fun.capabilities, {"risk_tier": "Low"})
        self.registry.register("motivate", self.fun.motivate, {"risk_tier": "Low"})
        self.registry.register("coin", self.fun.coin, {"risk_tier": "Low"})
        self.registry.register("dice", self.fun.dice, {"risk_tier": "Low"})
        self.registry.register("rand_num", self.fun.rand_num, {"risk_tier": "Low", "parameters": {"cmd": "string"}})

        # Web & App Handler Capabilities
        self.registry.register("open_app", handle_app, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        self.registry.register("open_website", handle_website, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        self.registry.register("play_media", play, {"risk_tier": "Low", "required_scope": "spotify_playback", "parameters": {"cmd": "string"}})
        self.registry.register("web_search", search, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        self.registry.register("web_browse", browse, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        self.registry.register("map_search", maps, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        self.registry.register("news_search", news, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        self.registry.register("translate_text", translate, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        self.registry.register("fallback", fallback, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
        self.registry.register("answer_knowledge", answer_knowledge, {"risk_tier": "Low", "parameters": {"cmd": "string"}})

    def process(self, cmd: str) -> bool:
        """Route command using the task planner and agent control plane."""
        cmd_lower = cmd.lower().strip()
        if not cmd_lower:
            return True

        # Check for immediate exit/sleep phrases
        exit_phrases = {
            "goodbye", "bye", "exit", "quit", "go offline", "terminate",
            "stop listening", "shutdown assistant", "close assistant",
            "exit assistant", "quit assistant", "turn off assistant",
            "sleep", "go to sleep", "sleep baby", "go sleep", "inactive"
        }
        if cmd_lower in exit_phrases:
            return False

        # Decompose the command into steps
        steps = self.planner.plan(cmd)
        
        # Track session boundary for context
        self.context.add_turn("user", cmd)

        for step in steps:
            cap_name = step["capability"]
            params = step["params"]

            if cap_name == "legacy_routing":
                # Fallback to the legacy static check logic
                logger.info(f"Routing step via legacy process: {params['cmd']}")
                success = self.legacy_process(params["cmd"])
                if not success:
                    # Keep going for other steps if multiple
                    pass
            else:
                cap = self.registry.get(cap_name)
                if not cap:
                    logger.error(f"Capability '{cap_name}' resolved by planner but not found in registry.")
                    continue

                # Control Plane Execution Boundary
                step_id = f"step_{int(time.time())}_{cap_name}"
                
                # 1. Policy check
                if not self.policy.evaluate(params.get("cmd", ""), cap.metadata):
                    self.audit.log_decision(step_id, cap_name, "blocked_by_policy")
                    self.speech.speak("Action blocked by policy rules.")
                    continue

                # 2. Authorization / Consent Check
                required_scope = cap.metadata.get("required_scope", "default")
                if not self.auth.check_permission(cap_name, required_scope):
                    # Request dynamic consent check back
                    self.speech.speak(f"I need your permission to access {required_scope or cap_name}. Do you allow this?")
                    consent_resp = self.speech.listen_active()
                    if consent_resp and any(w in consent_resp.lower() for w in ["yes", "yeah", "sure", "ok", "allow", "go ahead"]):
                        self.auth.grant_consent(cap_name, required_scope)
                        self.speech.speak("Permission granted.")
                    else:
                        self.speech.speak("Permission denied.")
                        self.audit.log_decision(step_id, cap_name, "blocked_by_auth")
                        continue

                # 3. Risk Gatekeeping
                if not self.gatekeeper.evaluate_and_prompt(cap_name, params, cap.metadata):
                    self.audit.log_decision(step_id, cap_name, "blocked_by_gatekeeper")
                    continue

                # 4. Resource Locking
                resource_to_lock = required_scope or cap_name
                lock_owner = step_id
                if not self.locks.acquire_lock(resource_to_lock, lock_owner):
                    self.speech.speak("The system resources are currently busy. Try again later.")
                    self.audit.log_decision(step_id, cap_name, "blocked_by_lock")
                    continue

                # 5. Execution
                success = False
                error_msg = None
                try:
                    logger.info(f"Executing step {cap_name} with params: {params}")
                    exec_params = {}
                    
                    # Inspect capability parameter names to only pass expected ones
                    try:
                        sig = inspect.signature(cap.handler)
                        handler_params = sig.parameters.keys()
                    except Exception:
                        handler_params = []
                        
                    if "cmd" in handler_params:
                        exec_params["cmd"] = params.get("cmd", "")
                    elif len(handler_params) > 0:
                        # If the handler takes parameter arguments, try passing cmd value to the first param
                        first_param_name = list(handler_params)[0]
                        if first_param_name not in ["self", "speech", "speech_engine", "s"]:
                            exec_params[first_param_name] = params.get("cmd", "")
                    
                    # Call execution
                    res = self.registry.execute(cap_name, exec_params, self.speech)
                    success = (res is not False)
                except Exception as e:
                    error_msg = str(e)
                    logger.exception(f"Execution failed for capability '{cap_name}': {e}")
                
                # 6. Post-Execution Verification
                expected_state = {}
                if cap_name == "open_app":
                    expected_state = {"process": params.get("cmd", ""), "running": True}
                
                verification_success = self.verification.verify_outcome(cap_name, expected_state)
                
                # 7. Recovery / Rollback
                if not success or not verification_success:
                    self.audit.log_decision(step_id, cap_name, "failed_execution", {"error": error_msg})
                    self.recovery.execute_rollback(self.speech)
                else:
                    self.audit.log_decision(step_id, cap_name, "success")
                    self.audit.log_usage(cap_name, params, True)

                # 8. Release Lock
                self.locks.release_lock(resource_to_lock, lock_owner)

        return True

    def legacy_process(self, cmd: str) -> bool:
        """Original keyword routing rules retained for complete backwards compatibility."""
        cmd = cmd.lower().strip()
        if not cmd: return True
        tokens = set(cmd.replace("'", " ").split())
        m = lambda kws: any(k in cmd for k in kws)
        has_word = lambda kws: any(k in tokens for k in kws)

        # Play/music
        if m(["play","put on"]) or (m(["spotify","youtube","yt"]) and m(["song","music","track","playlist","liked","video"])):
            play(self.speech, cmd); return True

        # Time/Date
        if m(["what time","tell time","current time","time now"]) or (has_word(["time"]) and not has_word(["timer","times"])):
            self.sys.tell_time(); return True
        if m(["what day","which day","day today","today is"]):
            self.sys.tell_day(); return True
        if m(["what date","today's date","current date","date today"]) or has_word(["date"]):
            self.sys.tell_date(); return True

        # Weather
        if m(["weather","temperature","forecast","mausam"]) or has_word(["temp"]):
            self.sys.weather(cmd); return True

        # Screenshot
        if m(["screenshot","screen shot","capture screen"]): self.sys.screenshot(); return True

        # Power
        if m(["shutdown","shut down"]): self.sys.confirm_action("shutdown", self.sys.shutdown); return True
        if m(["restart","reboot"]): self.sys.confirm_action("restart", self.sys.restart); return True
        if m(["cancel shutdown"]): self.sys.cancel_shutdown(); return True
        if m(["lock screen","lock computer","lock pc","lock my"]): self.sys.lock(); return True
        if "sleep" in cmd and m(["computer","pc","system","laptop"]): self.sys.sleep(); return True
        if "hibernate" in cmd: self.sys.hibernate(); return True
        if m(["log off","sign out"]): self.sys.logoff(); return True

        # Volume
        if m(["mute","unmute"]): self.sys.toggle_mute(); return True
        if m(["volume up","increase volume","louder"]): self.sys.vol_up(); return True
        if m(["volume down","decrease volume","quieter"]): self.sys.vol_down(); return True
        if m(["max volume","full volume"]): self.sys.vol_max(); return True

        # Brightness
        if m(["brightness up","increase brightness","brighter"]): self.sys.bright_up(); return True
        if m(["brightness down","decrease brightness","dimmer"]): self.sys.bright_down(); return True

        # Media
        if m(["pause","resume","play pause","stop music","stop song","stop video"]): self.auto.media_toggle(); return True
        if m(["next track","next song","skip"]): self.auto.media_next(); return True
        if m(["previous track","previous song"]): self.auto.media_prev(); return True

        # Windows
        if "minimize" in cmd and m(["all","everything"]): self.auto.min_all(); return True
        if "minimize" in cmd: self.auto.minimize(); return True
        if "maximize" in cmd: self.auto.maximize(); return True
        if m(["close window","close this","close app"]): self.auto.close_win(); return True
        if m(["switch window","alt tab"]): self.auto.switch_win(); return True
        if m(["show desktop","go to desktop"]) and "folder" not in cmd: self.auto.desktop(); return True
        if m(["snap left"]): self.auto.snap_left(); return True
        if m(["snap right"]): self.auto.snap_right(); return True
        if m(["fullscreen","full screen"]): self.auto.fullscreen(); return True

        # Typing
        if cmd.startswith("type "): self.auto.type_text(cmd); return True
        if m(["press enter","hit enter"]): self.auto.enter(); return True
        if m(["press escape","cancel"]): self.auto.escape(); return True
        if m(["press","shortcut","hotkey"]): self.auto.shortcut(cmd); return True

        # Clipboard
        if "copy" in cmd and m(["this","that","it"]): self.auto.copy(); return True
        if "paste" in cmd: self.auto.paste(); return True

        # Folders
        if m(["open downloads"]): self.auto.open_folder("Downloads"); return True
        if m(["open documents"]): self.auto.open_folder("Documents"); return True
        if m(["open pictures"]): self.auto.open_folder("Pictures"); return True
        if m(["open desktop folder"]): self.auto.open_folder("Desktop"); return True
        if m(["open folder","open directory"]): self.auto.open_folder_cmd(cmd); return True

        # System info
        if "battery" in cmd: self.sys.battery(); return True
        if m(["cpu","memory","ram","system status"]): self.sys.status(); return True
        if m(["disk","storage","space"]): self.sys.disk(); return True
        if m(["ip address","my ip"]): self.sys.ip(); return True
        if m(["uptime","running time"]): self.sys.uptime(); return True

        # Network
        if "wifi" in cmd and m(["off","disable"]): self.sys.wifi_off(); return True
        if "wifi" in cmd and m(["on","enable"]): self.sys.wifi_on(); return True
        if "bluetooth" in cmd: self.sys.bluetooth(); return True

        # Process
        if m(["kill","end task","force close"]): self.sys.kill(cmd); return True
        if "empty" in cmd and m(["recycle","trash"]): self.sys.empty_bin(); return True

        # Calculator
        if m(["calculate", "evaluate", "solve"]) or ("what is" in cmd and any(op in cmd for op in ["plus","minus","times","divided","multiplied","add","subtract","multiply","+","-","*","/"])):
            self.speech.set_intelligence_active(True)
            try:
                self.sys.calculate(cmd)
            finally:
                self.speech.set_intelligence_active(False)
            return True

        # Timers
        if m(["set a timer", "set timer", "start a timer", "start timer"]):
            self.sys.set_timer(cmd); return True

        # Notes & Reminders
        if m(["take a note", "take note", "write note", "write a note", "save note", "save a note", "write reminder", "write a reminder"]):
            self.sys.take_note(cmd); return True
        if m(["read notes", "read my notes", "show notes", "show my notes", "what are my notes", "what's my notes"]):
            self.sys.read_notes(); return True
        if m(["clear notes", "clear my notes", "delete notes", "delete my notes"]):
            self.sys.clear_notes(); return True

        # Search/Browse and knowledge helpers
        if "news" in cmd:
            self.speech.set_intelligence_active(True)
            try:
                news(self.speech, cmd)
            finally:
                self.speech.set_intelligence_active(False)
            return True
        if m(["map","maps","direction","directions","navigate"]):
            self.speech.set_intelligence_active(True)
            try:
                maps(self.speech, cmd)
            finally:
                self.speech.set_intelligence_active(False)
            return True
        if is_knowledge_query(cmd):
            self.speech.set_intelligence_active(True)
            try:
                if answer_knowledge(self.speech, cmd):
                    return True
            finally:
                self.speech.set_intelligence_active(False)
        if m(["translate","meaning of"]):
            self.speech.set_intelligence_active(True)
            try:
                translate(self.speech, cmd)
            finally:
                self.speech.set_intelligence_active(False)
            return True
        if m(["search","google","find","look up"]):
            self.speech.set_intelligence_active(True)
            try:
                search(self.speech, cmd)
            finally:
                self.speech.set_intelligence_active(False)
            return True
        if m(["show me","browse","go to","visit"]): browse(self.speech, cmd); return True

        # App launch (with fallback to website if not found locally)
        if m(["open","launch","start","run"]):
            if handle_app(self.speech, cmd): return True
            if handle_website(self.speech, cmd): return True

        # Known websites
        if handle_website(self.speech, cmd): return True

        # Fun
        if m(["joke","funny","make me laugh"]): self.fun.joke(); return True
        if m(["who are you","your name","introduce"]): self.fun.intro(); return True
        if m(["how are you","how you doing"]): self.fun.how_are_you(); return True
        if m(["thank","thanks","shukriya"]): self.fun.thanks(); return True
        if m(["good morning","good afternoon","good evening"]): self.fun.greet_time(); return True
        if m(["what can you do","help","capabilities"]): self.fun.capabilities(); return True
        if m(["motivate","motivation","inspire","quote"]): self.fun.motivate(); return True
        if m(["flip a coin","coin flip"]): self.fun.coin(); return True
        if m(["roll a dice","roll dice"]): self.fun.dice(); return True
        if m(["random number"]): self.fun.rand_num(cmd); return True

        # Fallback → Google
        self.speech.set_intelligence_active(True)
        try:
            fallback(self.speech, cmd)
        finally:
            self.speech.set_intelligence_active(False)
        return True
