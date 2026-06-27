"""Personality handler - jokes, greetings, capabilities, and fun in professional English."""
import random
import datetime
import re


class PersonalityHandler:
    def __init__(self, speech):
        self.s = speech

    def intro(self):
        self.s.speak(
            "Hello, I am Baby, your personal AI assistant. "
            "I can help you launch applications, play music, search the web, "
            "and manage your system settings. Let me know what you need."
        )

    def joke(self):
        self.s.speak(random.choice([
            "Why do programmers prefer dark mode? Because light attracts bugs.",
            "Why did the computer go to the doctor? Because it had a virus.",
            "An SQL query walks into a bar, walks up to two tables and asks, 'Can I join you?'",
            "What is the object-oriented way to become wealthy? Inheritance.",
            "Why do Java developers wear glasses? Because they can't C sharp.",
            "I told my computer I needed a break, and now it is sending me chocolate advertisements.",
            "Why did the developer go broke? Because they used up all their cache.",
            "What do you call a computer that sings? A Dell.",
            "How do trees access the internet? They log in.",
            "Why did the database administrator leave his wife? She had too many foreign keys."
        ]))

    def how_are_you(self):
        self.s.speak(random.choice([
            "I am doing well, thank you. How can I help you today?",
            "I'm ready to assist you. What can I do for you?",
            "All systems are functioning normally. How can I help you?",
            "I am at your service. What do you need today?"
        ]))

    def thanks(self):
        self.s.speak(random.choice([
            "You are very welcome.",
            "It is my pleasure to help.",
            "Anytime.",
            "Happy to help.",
            "Don't mention it."
        ]))

    def greet_time(self):
        h = datetime.datetime.now().hour
        if h < 12:
            self.s.speak("Good morning. How can I assist you today?")
        elif h < 17:
            self.s.speak("Good afternoon. What can I do for you?")
        else:
            self.s.speak("Good evening. How can I help you?")

    def capabilities(self):
        self.s.speak(
            "I can launch applications, play music on YouTube and Spotify, "
            "search the web, take screenshots, adjust volume and brightness, "
            "manage window layouts, check system status, and control system functions "
            "like Wi-Fi and power settings. Just tell me what you need."
        )

    def motivate(self):
        self.s.speak(random.choice([
            "Keep going. Every step forward is progress.",
            "Believe you can and you are halfway there.",
            "Failure is simply the opportunity to begin again, this time more intelligently.",
            "Today is a new opportunity. Make it count.",
            "Success is not final, failure is not fatal: it is the courage to continue that counts."
        ]))

    def coin(self):
        self.s.speak(f"The coin landed on {random.choice(['Heads','Tails'])}.")

    def dice(self):
        self.s.speak(f"You rolled a {random.randint(1,6)}.")

    def rand_num(self, cmd):
        nums = re.findall(r'\d+', cmd)
        if len(nums) >= 2:
            n1, n2 = int(nums[0]), int(nums[1])
            r = random.randint(min(n1, n2), max(n1, n2))
        else:
            r = random.randint(1, 100)
        self.s.speak(f"Your random number is {r}.")
