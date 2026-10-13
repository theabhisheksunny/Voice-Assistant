"""
Capability verifiers - map specific capabilities to real, observable
postconditions. Each verifier has the signature:

    verifier(engine, params, metadata, context) -> VerificationResult

``engine`` is a ``VerificationEngine`` providing observers and bounded polling.
``context`` may carry a pre-execution snapshot captured by the router (e.g.
the active media source before a next/previous command) so track changes can
be detected.

These verifiers intentionally return UNKNOWN (never VERIFIED) whenever the
state cannot be inspected reliably, so an action is never silently reported as
verified on evidence that does not exist.
"""
import logging
import re

from src.execution.verification.verification import failed, unknown, verified

logger = logging.getLogger(__name__)


def _requested_percent(params: dict):
    """Extract a 0-100 percentage from a spoken command, if present."""
    cmd = (params or {}).get("cmd", "") or ""
    match = re.search(r"(\d{1,3})\s*(?:percent|%)?", cmd.lower())
    if not match:
        return None
    value = int(match.group(1))
    return max(0, min(100, value))


def verify_app_launch(engine, params, metadata, context):
    """Verify the launched app's process is running.

    Uses the app module's own target->process-name resolution so verification
    matches the real launch logic. Returns UNKNOWN when no candidate process
    names can be resolved (e.g. protocol/URL launches with no stable process).
    """
    from src.execution.capabilities.apps import _candidate_process_names, _get_app_target

    cmd = (params or {}).get("cmd", "")
    target = _get_app_target(cmd)
    if not target or target == "default browser":
        return unknown("no stable process to verify for this launch target")

    candidates = _candidate_process_names(target)
    if not candidates:
        return unknown(f"could not resolve a process name for '{target}'")

    return engine.verify_process_running(candidates, expected_running=True)


def verify_close_app(engine, params, metadata, context):
    """Verify the closed app's process is no longer running."""
    from src.execution.capabilities.apps import _candidate_process_names, _get_close_app_target

    cmd = (params or {}).get("cmd", "")
    target = _get_close_app_target(cmd)
    if not target:
        return unknown("no close target resolved")

    candidates = _candidate_process_names(target)
    if not candidates:
        return unknown(f"could not resolve a process name for '{target}'")

    # Closing is cooperative (WM_CLOSE); give it the full bounded window.
    return engine.verify_process_running(candidates, expected_running=False)


def verify_volume_set(engine, params, metadata, context):
    """Verify volume reached the requested percentage."""
    requested = _requested_percent(params)
    if requested is None:
        return unknown("no explicit volume target in command")
    return engine.verify_volume(requested)


def verify_volume_max(engine, params, metadata, context):
    return engine.verify_volume(100, tolerance=2)


def verify_mute_on(engine, params, metadata, context):
    return engine.verify_mute(True)


def verify_mute_off(engine, params, metadata, context):
    return engine.verify_mute(False)


def verify_mute_toggle(engine, params, metadata, context):
    """Verify the mute state flipped relative to the pre-execution snapshot."""
    before = (context or {}).get("mute_before")
    if before is None:
        # No reliable baseline; we cannot confirm a flip occurred.
        return unknown("no pre-execution mute baseline")
    after = engine.observe_mute()
    if after is None:
        return unknown("mute state unobservable after toggle")
    if after != before:
        return verified(f"mute toggled {before} -> {after}", observed=after)
    return failed(f"mute did not change (stayed {after})", observed=after)


def verify_brightness_set(engine, params, metadata, context):
    requested = _requested_percent(params)
    if requested is None:
        return unknown("no explicit brightness target in command")
    return engine.verify_brightness(requested)


def _active_media(context):
    controller = (context or {}).get("media_controller")
    if controller is None:
        from src.media.media_session import get_media_controller

        controller = get_media_controller()
    return controller


def verify_media_playing(engine, params, metadata, context):
    """Verify an active media source is audible (playing)."""
    controller = _active_media(context)

    def check():
        try:
            return controller.get_active_media_source() is not None
        except Exception:
            return False

    from src.execution.verification.verification import _poll_until

    observed = _poll_until(check, engine.poll_timeout, engine.poll_interval)
    if observed:
        return verified("active media source detected")
    # Peak-based detection cannot distinguish "paused" from "silent track";
    # absence of an audible source is reported as UNKNOWN, not FAILED.
    return unknown("no audible media source detected (may be paused or silent)")


def verify_media_paused(engine, params, metadata, context):
    """Verify media is no longer audible after a pause."""
    controller = _active_media(context)

    def check():
        try:
            return controller.get_active_media_source() is None
        except Exception:
            return False

    from src.execution.verification.verification import _poll_until

    observed = _poll_until(check, engine.poll_timeout, engine.poll_interval)
    if observed:
        return verified("no audible media source after pause")
    return unknown("media still audible or state ambiguous")


def verify_track_changed(engine, params, metadata, context):
    """Verify the active track/source changed for next/previous commands.

    Compares the active media source before and after. Peak values fluctuate,
    so only a change in the identifying ``display_name``/``process`` counts.
    When the provider does not expose a distinguishable identity, returns
    UNKNOWN rather than guessing.
    """
    controller = _active_media(context)
    before = (context or {}).get("media_before")

    def identity(source):
        if not source:
            return None
        return source.get("display_name") or source.get("process")

    before_id = identity(before)

    from src.execution.verification.verification import _poll_until

    def check():
        try:
            after = controller.get_active_media_source()
        except Exception:
            return None
        after_id = identity(after)
        if after_id and before_id and after_id != before_id:
            return after_id
        return None

    changed = _poll_until(check, engine.poll_timeout, engine.poll_interval)
    if changed:
        return verified(f"track/source changed to {changed}")
    if before_id is None:
        return unknown("no baseline track identity to compare against")
    return unknown("track identity change not observable via audio session")
