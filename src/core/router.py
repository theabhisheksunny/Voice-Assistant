"""Command Router - dispatches voice commands to handlers."""
import logging
from src.core.handlers.apps import handle_app
from src.core.handlers.browser import handle_website, play, search, browse, maps, news, translate, fallback
from src.core.handlers.knowledge import answer_knowledge, is_knowledge_query
from src.core.handlers.system import SystemHandler
from src.core.handlers.automation import AutoHandler
from src.core.handlers.personality import PersonalityHandler
from src.utils.vocab import addr

logger = logging.getLogger(__name__)


class CommandRouter:
    def __init__(self, speech):
        self.speech = speech
        self.sys = SystemHandler(speech)
        self.auto = AutoHandler(speech)
        self.fun = PersonalityHandler(speech)

    def process(self, cmd: str) -> bool:
        """Route command. Returns False = exit."""
        cmd = cmd.lower().strip()
        if not cmd: return True
        tokens = set(cmd.replace("'", " ").split())
        m = lambda kws: any(k in cmd for k in kws)
        has_word = lambda kws: any(k in tokens for k in kws)

        # Exit
        exit_phrases = {
            "goodbye", "bye", "exit", "quit", "go offline", "terminate",
            "stop listening", "shutdown assistant", "close assistant",
            "exit assistant", "quit assistant", "turn off assistant",
        }
        if cmd in exit_phrases:
            return False

        # Play/music
        if m(["play","put on"]): play(self.speech, cmd); return True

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

        # Search/Browse and knowledge helpers
        if "news" in cmd: news(self.speech, cmd); return True
        if m(["map","maps","direction","directions","navigate"]): maps(self.speech, cmd); return True
        if is_knowledge_query(cmd) and answer_knowledge(self.speech, cmd): return True
        if m(["translate","meaning of"]): translate(self.speech, cmd); return True
        if m(["search","google","find","look up"]): search(self.speech, cmd); return True
        if m(["show me","browse","go to","visit"]): browse(self.speech, cmd); return True

        # Known websites
        if handle_website(self.speech, cmd): return True

        # App launch
        if m(["open","launch","start","run"]):
            if handle_app(self.speech, cmd): return True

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
        fallback(self.speech, cmd)
        return True
