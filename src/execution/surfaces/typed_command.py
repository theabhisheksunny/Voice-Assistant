"""Typed command surface for live router testing without microphone input."""
import argparse
import json

from src.execution.router.router import CommandRouter
from src.telemetry.tracing.logger import setup_logging


class ConsoleSpeech:
    def __init__(self, approvals=None):
        self.spoken = []
        self.approvals = list(approvals or [])
        self.intelligence_active = False
        self.user_interaction_active = False

    def speak(self, text, wait=True):
        self.spoken.append(text)
        print(text)

    def listen_active(self):
        if self.approvals:
            return self.approvals.pop(0)
        return ""

    def set_intelligence_active(self, active):
        self.intelligence_active = active

    def set_user_interaction_active(self, active):
        self.user_interaction_active = active


def run_typed_command(command: str, dry_run: bool = True, approvals=None) -> dict:
    speech = ConsoleSpeech(approvals=approvals)
    router = CommandRouter(speech, dry_run=dry_run)
    success = router.process(command)
    return {
        "success": success,
        "dry_run": dry_run,
        "spoken": list(speech.spoken),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Run a typed command through the assistant router.")
    parser.add_argument("command", nargs="+", help="Command text to route.")
    parser.add_argument("--execute", action="store_true", help="Execute side-effecting commands instead of dry-run.")
    parser.add_argument("--approval", action="append", default=[], help="Approval responses for gatekeeper prompts.")
    parser.add_argument("--json", action="store_true", help="Print a JSON result after spoken lines.")
    args = parser.parse_args(argv)

    setup_logging()
    result = run_typed_command(" ".join(args.command), dry_run=not args.execute, approvals=args.approval)
    if args.json:
        print(json.dumps(result, indent=2))
    return 0 if result["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
