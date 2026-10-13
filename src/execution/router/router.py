"""Command Router - dispatches voice commands to handlers via the agentic control plane."""
import time
import logging
import inspect
import uuid
import re
from src.execution.capabilities.apps import close_app, handle_app, is_known_app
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
from src.execution.verification import verifiers as cap_verifiers
from src.execution.recovery.recovery import RecoveryEngine
from src.telemetry.audit.audit import AuditLogger
from src.execution.router.gatekeeper import RiskGatekeeper
from src.system.permissions.locks import ResourceLockManager

logger = logging.getLogger(__name__)


def _normalize_for_intent(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def intent_contains(text: str, phrase: str) -> bool:
    """Match whole words/phrases instead of arbitrary substrings."""
    text = _normalize_for_intent(text)
    phrase = _normalize_for_intent(phrase)
    if not phrase:
        return False
    if re.search(r"\w", phrase):
        pattern = r"(?<!\w)" + re.escape(phrase).replace(r"\ ", r"\s+") + r"(?!\w)"
        return re.search(pattern, text) is not None
    return phrase in text


def intent_contains_any(text: str, phrases) -> bool:
    return any(intent_contains(text, phrase) for phrase in phrases)


def intent_startswith(text: str, phrase: str) -> bool:
    text = _normalize_for_intent(text)
    phrase = _normalize_for_intent(phrase)
    return text == phrase or text.startswith(f"{phrase} ")


def register_system_capabilities(registry: CapabilityRegistry, system_handler: SystemHandler):
    registry.register("tell_time", system_handler.tell_time, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("tell_day", system_handler.tell_day, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("tell_date", system_handler.tell_date, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("weather", system_handler.weather, {"risk_tier": "Low", "parameters": {"cmd": "string"}, "dry_run_execute": True})
    registry.register(
        "set_default_weather_city",
        system_handler.set_default_weather_city,
        {"risk_tier": "Low", "parameters": {"cmd": "string"}},
    )
    registry.register("screenshot", system_handler.screenshot, {"risk_tier": "Low"})
    registry.register("shutdown", system_handler.shutdown, {"risk_tier": "High", "required_autonomy": "assisted"})
    registry.register("restart", system_handler.restart, {"risk_tier": "High", "required_autonomy": "assisted"})
    registry.register("cancel_shutdown", system_handler.cancel_shutdown, {"risk_tier": "Medium"})
    registry.register("lock_screen", system_handler.lock, {"risk_tier": "Low"})
    registry.register("sleep_system", system_handler.sleep, {"risk_tier": "Medium"})
    registry.register("hibernate_system", system_handler.hibernate, {"risk_tier": "Medium"})
    registry.register("logoff_system", system_handler.logoff, {"risk_tier": "Medium"})
    registry.register("toggle_mute", system_handler.toggle_mute, {"risk_tier": "Low", "verifier": cap_verifiers.verify_mute_toggle})
    registry.register("volume_up", system_handler.vol_up, {"risk_tier": "Low", "parameters": {"cmd": {"required": False}}})
    registry.register("volume_down", system_handler.vol_down, {"risk_tier": "Low", "parameters": {"cmd": {"required": False}}})
    registry.register("set_volume", system_handler.set_volume_level, {"risk_tier": "Low", "parameters": {"cmd": "string"}, "verifier": cap_verifiers.verify_volume_set})
    registry.register("volume_max", system_handler.vol_max, {"risk_tier": "Medium", "verifier": cap_verifiers.verify_volume_max})
    registry.register("brightness_up", system_handler.bright_up, {"risk_tier": "Low"})
    registry.register("brightness_down", system_handler.bright_down, {"risk_tier": "Low"})
    registry.register("set_brightness", system_handler.set_brightness_level, {"risk_tier": "Low", "parameters": {"cmd": "string"}, "verifier": cap_verifiers.verify_brightness_set})
    registry.register("battery_status", system_handler.battery, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("system_status", system_handler.status, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("disk_space", system_handler.disk, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("ip_address", system_handler.ip, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("system_uptime", system_handler.uptime, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("wifi_off", system_handler.wifi_off, {"risk_tier": "Medium"})
    registry.register("wifi_on", system_handler.wifi_on, {"risk_tier": "Medium"})
    registry.register("bluetooth", system_handler.bluetooth, {"risk_tier": "Low"})
    registry.register("kill_process", system_handler.kill, {"risk_tier": "High", "parameters": {"cmd": "string"}})
    registry.register("empty_recycle_bin", system_handler.empty_bin, {"risk_tier": "Medium"})
    registry.register("calculate", system_handler.calculate, {"risk_tier": "Low", "parameters": {"cmd": "string"}, "dry_run_execute": True})
    registry.register("set_timer", system_handler.set_timer, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
    registry.register("take_note", system_handler.take_note, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
    registry.register("read_notes", system_handler.read_notes, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("clear_notes", system_handler.clear_notes, {"risk_tier": "Medium"})


def register_automation_capabilities(registry: CapabilityRegistry, automation_handler: AutoHandler):
    registry.register("media_toggle", automation_handler.media_toggle, {"risk_tier": "Low"})
    registry.register("media_pause", automation_handler.media_pause, {"risk_tier": "Low", "verifier": cap_verifiers.verify_media_paused})
    registry.register("media_resume", automation_handler.media_resume, {"risk_tier": "Low", "verifier": cap_verifiers.verify_media_playing})
    registry.register("media_next", automation_handler.media_next, {"risk_tier": "Low", "verifier": cap_verifiers.verify_track_changed})
    registry.register("media_prev", automation_handler.media_prev, {"risk_tier": "Low", "verifier": cap_verifiers.verify_track_changed})
    registry.register("minimize_all", automation_handler.min_all, {"risk_tier": "Low"})
    registry.register("minimize_window", automation_handler.minimize, {"risk_tier": "Low"})
    registry.register("maximize_window", automation_handler.maximize, {"risk_tier": "Low"})
    registry.register("close_window", automation_handler.close_win, {"risk_tier": "Low"})
    registry.register("switch_window", automation_handler.switch_win, {"risk_tier": "Low"})
    registry.register("show_desktop", automation_handler.desktop, {"risk_tier": "Low"})
    registry.register("snap_left", automation_handler.snap_left, {"risk_tier": "Low"})
    registry.register("snap_right", automation_handler.snap_right, {"risk_tier": "Low"})
    registry.register("fullscreen", automation_handler.fullscreen, {"risk_tier": "Low"})
    registry.register("type_text", automation_handler.type_text, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
    registry.register("press_enter", automation_handler.enter, {"risk_tier": "Low"})
    registry.register("press_escape", automation_handler.escape, {"risk_tier": "Low"})
    registry.register("shortcut", automation_handler.shortcut, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
    registry.register("copy", automation_handler.copy, {"risk_tier": "Low"})
    registry.register("paste", automation_handler.paste, {"risk_tier": "Low"})
    registry.register("open_folder", automation_handler.open_folder, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
    registry.register("open_folder_cmd", automation_handler.open_folder_cmd, {"risk_tier": "Low", "parameters": {"cmd": "string"}})


def register_personality_capabilities(registry: CapabilityRegistry, personality_handler: PersonalityHandler):
    registry.register("joke", personality_handler.joke, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("intro", personality_handler.intro, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("how_are_you", personality_handler.how_are_you, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("thanks", personality_handler.thanks, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("greet_time", personality_handler.greet_time, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("capabilities", personality_handler.capabilities, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("motivate", personality_handler.motivate, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("coin", personality_handler.coin, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("dice", personality_handler.dice, {"risk_tier": "Low", "dry_run_execute": True})
    registry.register("rand_num", personality_handler.rand_num, {"risk_tier": "Low", "parameters": {"cmd": "string"}, "dry_run_execute": True})


def register_web_capabilities(registry: CapabilityRegistry):
    registry.register("open_app", handle_app, {"risk_tier": "Low", "parameters": {"cmd": "string"}, "verifier": cap_verifiers.verify_app_launch})
    registry.register("close_app", close_app, {"risk_tier": "Low", "parameters": {"cmd": "string"}, "verifier": cap_verifiers.verify_close_app})
    registry.register("open_website", handle_website, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
    registry.register("play_media", play, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
    registry.register("web_search", search, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
    registry.register("web_browse", browse, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
    registry.register("map_search", maps, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
    registry.register("news_search", news, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
    registry.register("translate_text", translate, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
    registry.register("fallback", fallback, {"risk_tier": "Low", "parameters": {"cmd": "string"}})
    registry.register("answer_knowledge", answer_knowledge, {"risk_tier": "Low", "parameters": {"cmd": "string"}})


class CommandRouter:
    def __init__(self, speech, dry_run: bool = None):
        self.speech = speech
        if dry_run is None:
            from src.config.settings import DRY_RUN_MODE
            dry_run = DRY_RUN_MODE
        self.dry_run = dry_run
        
        # Core Governance Plane Skeletons
        self.audit = AuditLogger()
        self.context = ContextManager()
        self.policy = PolicyEngine()
        self.auth = AuthorizationManager()
        self.registry = CapabilityRegistry()
        self.locks = ResourceLockManager()
        self.verification = VerificationEngine()
        self.recovery = RecoveryEngine()
        from src.telemetry.metrics.collector import get_metrics
        self.metrics = get_metrics()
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
        register_system_capabilities(self.registry, self.sys)
        register_automation_capabilities(self.registry, self.auto)
        register_personality_capabilities(self.registry, self.fun)
        register_web_capabilities(self.registry)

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

        all_steps_succeeded = True
        for step in steps:
            cap_name = step["capability"]
            params = step["params"]

            if cap_name == "legacy_routing":
                # Fallback to the legacy static check logic
                logger.info(f"Routing step via legacy process: {params['cmd']}")
                success = self.legacy_process(params["cmd"])
                if not success:
                    all_steps_succeeded = False
                    logger.warning("Legacy routing step failed for command segment: %s", params["cmd"])
                    break
            else:
                if not self._execute_capability(cap_name, params):
                    all_steps_succeeded = False
                    logger.warning("Capability step failed: %s", cap_name)
                    break

        return all_steps_succeeded

    def _execute_capability(self, cap_name: str, params: dict = None) -> bool:
        """Executes one capability through the common governance boundary."""
        params = params or {}
        cap = self.registry.get(cap_name)
        if not cap:
            logger.error("Capability '%s' is not registered.", cap_name)
            return False

        step_id = f"step_{time.time_ns()}_{cap_name}_{uuid.uuid4().hex[:8]}"
        command_text = params.get("cmd", "")
        metadata = cap.metadata or {}

        if not self.policy.evaluate(command_text, metadata):
            self.audit.log_decision(step_id, cap_name, "blocked_by_policy")
            self.speech.speak("Action blocked by policy rules.")
            return False

        allowed_sessions = metadata.get("allowed_sessions", [])
        if not self.context.is_session_allowed(allowed_sessions):
            self.audit.log_decision(step_id, cap_name, "blocked_by_session")
            self.speech.speak("That action is not allowed in the current session.")
            return False

        if self.dry_run and not metadata.get("dry_run_execute", False):
            logger.info("Dry run: would execute capability '%s' with params: %s", cap_name, params)
            self.audit.log_decision(step_id, cap_name, "dry_run")
            self.audit.log_usage(cap_name, params, True)
            self.speech.speak(f"Dry run: would execute {cap_name.replace('_', ' ')}.")
            return True

        required_scope = metadata.get("required_scope", "default")
        if self._requires_consent(metadata) and not self.auth.check_permission(cap_name, required_scope):
            self.speech.speak(f"I need your permission to access {required_scope or cap_name}. Do you allow this?")
            consent_resp = self.speech.listen_active()
            if consent_resp and any(w in consent_resp.lower() for w in ["yes", "yeah", "sure", "ok", "allow", "go ahead"]):
                self.auth.grant_consent(cap_name, required_scope)
                self.speech.speak("Permission granted.")
            else:
                self.speech.speak("Permission denied.")
                self.audit.log_decision(step_id, cap_name, "blocked_by_auth")
                return False

        if not self.gatekeeper.evaluate_and_prompt(cap_name, params, metadata):
            self.audit.log_decision(step_id, cap_name, "blocked_by_gatekeeper")
            return False

        resource_to_lock = metadata.get("resource", required_scope or cap_name)
        lock_owner = step_id
        if not self.locks.acquire_lock(resource_to_lock, lock_owner):
            self.speech.speak("The system resources are currently busy. Try again later.")
            self.audit.log_decision(step_id, cap_name, "blocked_by_lock")
            return False

        # Capture a pre-execution snapshot so state-change verifiers (mute
        # toggle, track change) have a baseline to compare against.
        verify_context = self._pre_execution_context(cap_name, metadata)

        success = False
        error_msg = None
        should_verify = False
        exec_start = time.perf_counter()
        try:
            exec_params = self._capability_exec_params(cap.handler, params)
            logger.info("Executing step %s with params: %s", cap_name, exec_params)
            res = self.registry.execute(cap_name, exec_params, self.speech)
            success = (res is not False)
            should_verify = True
        except Exception as e:
            error_msg = str(e)
            logger.exception("Execution failed for capability '%s': %s", cap_name, e)
        finally:
            # Determine the explicit verification outcome. A handler that threw
            # is a confirmed failure and is never "verified".
            if should_verify and success:
                verification = self.verification.verify(cap_name, metadata, params, verify_context)
            else:
                from src.execution.verification.verification import failed as _failed
                verification = _failed("handler returned failure or raised")

            handler_ok = success
            confirmed_failure = (not handler_ok) or verification.is_failed

            recovery_record = {"attempted": False, "succeeded": False, "detail": "n/a"}
            if confirmed_failure:
                # Recover ONLY on a confirmed failure, and only when safe.
                recovery_record = self.recovery.recover(
                    cap_name,
                    metadata,
                    verification_engine=self.verification,
                    params=params,
                    context=verify_context,
                    speech_engine=self.speech,
                )
                final_status = "recovered" if recovery_record.get("succeeded") else "failed_execution"
            elif verification.is_unknown:
                # Handler succeeded but postcondition unobservable. Not a
                # failure: do not recover, do not claim VERIFIED.
                final_status = "unverified"
            else:
                final_status = "success"

            self.audit.log_decision(
                step_id,
                cap_name,
                final_status,
                {
                    "error": error_msg,
                    "handler_ok": handler_ok,
                    "verification": verification.to_audit(),
                    "recovery": recovery_record,
                },
            )
            if final_status in ("success", "unverified"):
                self.audit.log_usage(cap_name, params, True)
            else:
                self.audit.log_usage(cap_name, params, False, error=error_msg)

            try:
                self.metrics.record_execution(
                    cap_name,
                    final_status,
                    duration_ms=(time.perf_counter() - exec_start) * 1000.0,
                    verification_outcome=verification.outcome.value,
                )
            except Exception:
                logger.debug("Metrics recording failed (non-fatal).", exc_info=True)

            self.recovery.clear()
            self.locks.release_lock(resource_to_lock, lock_owner)

        return success

    def _pre_execution_context(self, cap_name: str, metadata: dict) -> dict:
        """Snapshot observable state needed by state-change verifiers.

        Best-effort and non-blocking: any failure degrades to a missing
        baseline, which the verifier reports as UNKNOWN rather than guessing.
        """
        context = {}
        verifier = (metadata or {}).get("verifier")
        verifier_name = getattr(verifier, "__name__", "")
        try:
            if verifier_name == "verify_mute_toggle":
                context["mute_before"] = self.verification.observe_mute()
            elif verifier_name == "verify_track_changed":
                try:
                    from src.media.media_session import get_media_controller
                    controller = get_media_controller()
                    context["media_before"] = controller.get_active_media_source()
                    context["media_controller"] = controller
                except Exception:
                    context["media_before"] = None
        except Exception:
            logger.debug("Failed to capture pre-execution context for %s.", cap_name, exc_info=True)
        return context

    def _capability_exec_params(self, handler, params: dict) -> dict:
        """Passes only parameters accepted by the registered handler."""
        try:
            sig = inspect.signature(handler)
            handler_params = list(sig.parameters.keys())
        except Exception:
            handler_params = []

        if "cmd" in handler_params:
            return {name: params[name] for name in handler_params if name in params and name != "speech"}
        if handler_params:
            first_param_name = handler_params[0]
            if first_param_name not in ["self", "speech", "speech_engine", "s"]:
                return {first_param_name: params.get("cmd", "")}
        return {}

    def _requires_consent(self, metadata: dict) -> bool:
        """Low-risk local defaults should feel instant; external scopes require consent."""
        if metadata.get("requires_consent"):
            return True
        scope = metadata.get("required_scope", "default")
        return bool(scope and scope != "default")

    def _route(self, cap_name: str, cmd: str = "") -> bool:
        params = {"cmd": cmd} if cmd else {}
        return self._execute_capability(cap_name, params)

    def _route_intelligent(self, cap_name: str, cmd: str = "") -> bool:
        self.speech.set_intelligence_active(True)
        try:
            return self._route(cap_name, cmd)
        finally:
            self.speech.set_intelligence_active(False)

    def legacy_process(self, cmd: str) -> bool:
        """Original keyword routing rules retained for complete backwards compatibility."""
        cmd = cmd.lower().strip()
        if not cmd: return True
        tokens = set(cmd.replace("'", " ").split())

        def m(kws):
            return intent_contains_any(cmd, kws)

        def has_word(kws):
            return any(k in tokens for k in kws)

        # Play/music
        if m(["play","put on"]) or (m(["spotify","youtube","yt"]) and m(["song","music","track","playlist","liked","video"])):
            return self._route("play_media", cmd)

        # Time/Date
        if m(["what time","tell time","current time","time now"]) or (has_word(["time"]) and not has_word(["timer","times"])):
            return self._route("tell_time")
        if m(["what day","which day","day today","today is"]):
            return self._route("tell_day")
        if m(["what date","today's date","current date","date today"]) or has_word(["date"]):
            return self._route("tell_date")

        # Weather
        if m([
            "set default weather city",
            "set weather city",
            "remember my weather city",
            "remember my city",
            "set default location",
        ]):
            return self._route("set_default_weather_city", cmd)
        if m(["weather","temperature","forecast","mausam"]) or has_word(["temp"]):
            return self._route("weather", cmd)

        # Screenshot
        if m(["screenshot","screen shot","capture screen"]): return self._route("screenshot")

        # Power
        if m(["shutdown","shut down"]): return self._route("shutdown")
        if m(["restart","reboot"]): return self._route("restart")
        if m(["cancel shutdown"]): return self._route("cancel_shutdown")
        if m(["lock screen","lock computer","lock pc","lock my"]): return self._route("lock_screen")
        if has_word(["sleep"]) and m(["computer","pc","system","laptop"]): return self._route("sleep_system")
        if has_word(["hibernate"]): return self._route("hibernate_system")
        if m(["log off","sign out"]): return self._route("logoff_system")

        # Volume
        if m(["mute","unmute"]): return self._route("toggle_mute")
        if m(["set volume", "volume to"]): return self._route("set_volume", cmd)
        if m(["volume up","increase volume","louder"]): return self._route("volume_up", cmd)
        if m(["volume down","decrease volume","quieter"]): return self._route("volume_down", cmd)
        if m(["max volume","full volume"]): return self._route("volume_max")

        # Brightness
        if m(["set brightness", "brightness to"]): return self._route("set_brightness", cmd)
        if m(["brightness up","increase brightness","brighter"]): return self._route("brightness_up")
        if m(["brightness down","decrease brightness","dimmer"]): return self._route("brightness_down")

        # Media
        if m(["resume", "resume spotify", "continue", "continue music", "continue playback"]):
            return self._route("media_resume")
        if m([
            "pause", "play pause", "stop it", "stop playback",
            "stop music", "stop song", "stop video", "stop spotify", "pause spotify",
        ]):
            return self._route("media_pause")
        if cmd in ["next", "skip", "next track", "next song"] or m(["next track","next song","skip"]): return self._route("media_next")
        if cmd in ["previous", "prev", "back", "last", "last track", "previous track", "previous song"] or m(["previous track","previous song","last track"]): return self._route("media_prev")

        # Windows
        if self._is_close_app_command(cmd):
            return self._route("close_app", cmd)
        if has_word(["minimize"]) and m(["all","everything"]): return self._route("minimize_all")
        if has_word(["minimize"]): return self._route("minimize_window")
        if has_word(["maximize"]): return self._route("maximize_window")
        if m(["close window","close this","close app"]): return self._route("close_window")
        if m(["switch window","alt tab"]): return self._route("switch_window")
        if m(["show desktop","go to desktop"]) and not has_word(["folder"]): return self._route("show_desktop")
        if m(["snap left"]): return self._route("snap_left")
        if m(["snap right"]): return self._route("snap_right")
        if m(["fullscreen","full screen"]): return self._route("fullscreen")

        # Typing
        if intent_startswith(cmd, "type"): return self._route("type_text", cmd)
        if m(["press enter","hit enter"]): return self._route("press_enter")
        if m(["press escape","cancel"]): return self._route("press_escape")
        if m(["press","shortcut","hotkey"]): return self._route("shortcut", cmd)

        # Clipboard
        if has_word(["copy"]) and m(["this","that","it"]): return self._route("copy")
        if has_word(["paste"]): return self._route("paste")

        # Folders
        if m(["open downloads"]): return self._route("open_folder", "Downloads")
        if m(["open documents"]): return self._route("open_folder", "Documents")
        if m(["open pictures"]): return self._route("open_folder", "Pictures")
        if m(["open desktop folder"]): return self._route("open_folder", "Desktop")
        if m(["open folder","open directory"]): return self._route("open_folder_cmd", cmd)

        # System info
        if has_word(["battery"]): return self._route("battery_status")
        if m(["cpu","memory","ram","system status"]): return self._route("system_status")
        if m(["disk","storage","space"]): return self._route("disk_space")
        if m(["ip address","my ip"]): return self._route("ip_address")
        if m(["uptime","running time"]): return self._route("system_uptime")

        # Network
        if has_word(["wifi"]) and m(["off","disable"]): return self._route("wifi_off")
        if has_word(["wifi"]) and m(["on","enable"]): return self._route("wifi_on")
        if has_word(["bluetooth"]): return self._route("bluetooth")

        # Process
        if m(["kill","end task","force close"]): return self._route("kill_process", cmd)
        if has_word(["empty"]) and m(["recycle","trash"]): return self._route("empty_recycle_bin")

        # Calculator
        if m(["calculate", "evaluate", "solve"]) or (
            m(["what is"]) and (m(["plus","minus","times","divided","multiplied","add","subtract","multiply"]) or any(op in cmd for op in ["+","-","*","/"]))
        ):
            return self._route_intelligent("calculate", cmd)

        # Timers
        if m(["set a timer", "set timer", "start a timer", "start timer"]):
            return self._route("set_timer", cmd)

        # Notes & Reminders
        if m(["take a note", "take note", "write note", "write a note", "save note", "save a note", "write reminder", "write a reminder"]):
            return self._route("take_note", cmd)
        if m(["read notes", "read my notes", "show notes", "show my notes", "what are my notes", "what's my notes"]):
            return self._route("read_notes")
        if m(["clear notes", "clear my notes", "delete notes", "delete my notes"]):
            return self._route("clear_notes")

        # App-native media intents should be handled before generic web search/open fallbacks.
        if self._is_spotify_media_command(cmd):
            return self._route("play_media", cmd)

        # Search/Browse and knowledge helpers
        if has_word(["news"]):
            return self._route_intelligent("news_search", cmd)
        if m(["map","maps","direction","directions","navigate"]):
            return self._route_intelligent("map_search", cmd)
        if is_knowledge_query(cmd):
            if self._route_intelligent("answer_knowledge", cmd):
                return True
        if m(["translate","meaning of"]):
            return self._route_intelligent("translate_text", cmd)
        if m(["search","google","find","look up"]):
            return self._route_intelligent("web_search", cmd)
        if m(["show me","browse","go to","visit"]): return self._route("web_browse", cmd)

        # App launch (with fallback to website if not found locally)
        if m(["open","launch","start","run"]):
            if self._route("open_app", cmd): return True
            if self._route("open_website", cmd): return True
            return self._execute_capability(
                "fallback",
                {
                    "cmd": cmd,
                    "reason": "I couldn't find that app or website. Searching the web instead.",
                },
            )

        # Direct app names should prefer installed applications over browser fallbacks
        if is_known_app(cmd):
            if self._route("open_app", cmd): return True

        # Known websites
        if self._route("open_website", cmd): return True

        # Fun
        if m(["joke","funny","make me laugh"]): return self._route("joke")
        if m(["who are you","your name","introduce"]): return self._route("intro")
        if m(["how are you","how you doing"]): return self._route("how_are_you")
        if m(["thank","thanks","shukriya"]): return self._route("thanks")
        if m(["good morning","good afternoon","good evening"]): return self._route("greet_time")
        if m(["what can you do","help","capabilities"]): return self._route("capabilities")
        if m(["motivate","motivation","inspire","quote"]): return self._route("motivate")
        if m(["flip a coin","coin flip"]): return self._route("coin")
        if m(["roll a dice","roll dice"]): return self._route("dice")
        if m(["random number"]): return self._route("rand_num", cmd)

        # Fallback → Google
        return self._route_intelligent("fallback", cmd)

    def _is_close_app_command(self, cmd: str) -> bool:
        if not intent_contains_any(cmd, ["close", "quit", "exit", "stop"]):
            return False
        if intent_contains_any(cmd, ["window", "this", "current"]):
            return False
        close_prefixes = [
            "close", "close the", "quit", "quit the", "exit", "exit the", "stop", "stop the",
        ]
        return any(intent_startswith(cmd, prefix) for prefix in close_prefixes)

    def _is_spotify_media_command(self, cmd: str) -> bool:
        if not intent_contains(cmd, "spotify"):
            return False

        bare_open_commands = {"open spotify", "launch spotify", "start spotify", "run spotify"}
        if cmd.strip() in bare_open_commands:
            return False

        collection_words = [
            "liked", "playlist", "playlists", "album", "albums", "artist", "artists",
            "podcast", "podcasts", "queue", "track", "song", "music",
        ]
        search_phrases = ["search spotify", "search on spotify", "search in spotify", "find on spotify"]
        action_words = ["play", "put on", "search", "find", "show", "open"]

        return (
            intent_contains_any(cmd, collection_words)
            or intent_contains_any(cmd, search_phrases)
            or intent_contains_any(cmd, action_words)
        )
