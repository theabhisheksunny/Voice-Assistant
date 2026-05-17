"""Personality handler - jokes, greetings, fun. Hindi+English mix."""
import random, datetime, re
from src.utils.vocab import addr


class PersonalityHandler:
    def __init__(self, speech):
        self.s = speech

    def intro(self):
        self.s.speak(
            f"Main hoon Baby, tera personal AI assistant, {addr()}. "
            f"Apps, music, search, system control — sab voice se. Bol kya chahiye!"
        )

    def joke(self):
        self.s.speak(random.choice([
            "Programmers dark mode kyun use karte hain? Because light attracts bugs!",
            "Computer ko thand kyun lagi? Usne Windows khuli chhod di!",
            "SQL query bar mein gayi, do tables dekhi aur boli: Can I join you?",
            "Object-oriented way to get rich? Inheritance!",
            "Java developers glasses kyun pehnte hain? Because they can't C sharp!",
            "Maine computer ko bola I need a break. Ab wo Kit-Kat ads bhej raha hai!",
            "Developer broke kyun hua? Usne saara cache use kar liya!",
            "Computer jo gaata hai usse kya kehte hain? A-Dell!",
            "Trees internet kaise use karti hain? They log in!",
            f"Ek bug ne doosre bug se kaha: Tum yahan kya kar rahe ho? Dono bole: same project, {addr()}!",
        ]))

    def how_are_you(self):
        self.s.speak(random.choice([
            f"Ekdum first class, {addr()}. All systems go!",
            f"Mast hoon, {addr()}. Bol kya karna hai?",
            f"Top form mein hoon, {addr()}. Ready for action!",
            f"Bilkul fit, {addr()}. Circuits sab green hai!",
        ]))

    def thanks(self):
        self.s.speak(random.choice([
            f"Koi baat nahi, {addr()}.",
            f"Anytime, {addr()}!",
            f"Tera hi toh kaam hai, {addr()}.",
            f"Mention not, {addr()}.",
            f"Khushi hui help karke, {addr()}.",
        ]))

    def greet_time(self):
        h = datetime.datetime.now().hour
        if h < 12: self.s.speak(f"Good morning, {addr()}! Aaj ka din productive banate hain!")
        elif h < 17: self.s.speak(f"Good afternoon, {addr()}! Kya help chahiye?")
        else: self.s.speak(f"Good evening, {addr()}! Bata kya karna hai?")

    def capabilities(self):
        self.s.speak(
            f"Main apps khol sakta hoon, music play kar sakta hoon, Google ya YouTube pe search, "
            f"screenshot, volume, brightness, windows manage, files open, weather, time, battery check, "
            f"WiFi control, process kill, aur jo samajh na aaye wo Google pe search kar deta hoon. "
            f"Bas bol 'Hey Baby' aur command de, {addr()}!"
        )

    def motivate(self):
        self.s.speak(random.choice([
            f"Mehnat ka koi shortcut nahi hota, {addr()}. Keep grinding!",
            f"Tu kar sakta hai, {addr()}. Believe in yourself!",
            f"Failure sirf ek step hai success ki taraf, {addr()}.",
            f"Aaj ka din tera hai, {addr()}. Make it count!",
            f"Champions woh nahi jo kabhi nahi girte, woh hain jo har baar uthte hain, {addr()}.",
        ]))

    def coin(self):
        self.s.speak(f"Coin flip: {random.choice(['Heads','Tails'])}, {addr()}!")

    def dice(self):
        self.s.speak(f"Dice roll: {random.randint(1,6)}, {addr()}!")

    def rand_num(self, cmd):
        nums = re.findall(r'\d+', cmd)
        if len(nums) >= 2: r = random.randint(int(nums[0]), int(nums[1]))
        else: r = random.randint(1, 100)
        self.s.speak(f"Random number: {r}, {addr()}.")
