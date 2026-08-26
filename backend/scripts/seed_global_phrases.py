#!/usr/bin/env python3
"""
Seed global phrases (rude / conversational) into the database and ChromaDB.

Run from the backend/ directory:
    python3 scripts/seed_global_phrases.py
"""
import sys
import os

# Ensure backend/ is on the path so `from app import app` and
# `from database import ...` resolve correctly regardless of invocation location.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app
from database import db, GlobalPhrase
from services.embedding import embed_global_phrase

_R_GREET = "Hi there! I'm the lab FAQ assistant. What would you like to know?"
_R_THANKS = "You're welcome! Feel free to ask if you have any more questions."
_R_BYE   = "Goodbye! Good luck in the lab."
_R_META  = "I'm the lab FAQ assistant — I can answer questions about the lab based on the FAQ content. Go ahead and ask!"

_R_RUDE1 = "I understand that can be frustrating. Please ask your question and I'll do my best to help."
_R_RUDE2 = "I'm sorry I wasn't able to help. Feel free to ask again or speak with a staff member."
_R_RUDE3 = "I'm here whenever you have a question — just ask."

PHRASES = [
    # ------------------------------------------------------------------ #
    # CONVERSATIONAL — Greetings (25)                                     #
    # ------------------------------------------------------------------ #
    {"category": "conversational", "phrase": "hi",                          "response": _R_GREET},
    {"category": "conversational", "phrase": "hello",                       "response": _R_GREET},
    {"category": "conversational", "phrase": "hey",                         "response": _R_GREET},
    {"category": "conversational", "phrase": "good morning",                "response": _R_GREET},
    {"category": "conversational", "phrase": "good afternoon",              "response": _R_GREET},
    {"category": "conversational", "phrase": "good evening",               "response": _R_GREET},
    {"category": "conversational", "phrase": "hi there",                   "response": _R_GREET},
    {"category": "conversational", "phrase": "hello there",                "response": _R_GREET},
    {"category": "conversational", "phrase": "hey there",                  "response": _R_GREET},
    {"category": "conversational", "phrase": "hiya",                       "response": _R_GREET},
    {"category": "conversational", "phrase": "howdy",                      "response": _R_GREET},
    {"category": "conversational", "phrase": "sup",                        "response": _R_GREET},
    {"category": "conversational", "phrase": "what's up",                  "response": _R_GREET},
    {"category": "conversational", "phrase": "whats up",                   "response": _R_GREET},
    {"category": "conversational", "phrase": "yo",                         "response": _R_GREET},
    {"category": "conversational", "phrase": "hi!",                        "response": _R_GREET},
    {"category": "conversational", "phrase": "hello!",                     "response": _R_GREET},
    {"category": "conversational", "phrase": "hey!",                       "response": _R_GREET},
    {"category": "conversational", "phrase": "hii",                        "response": _R_GREET},
    {"category": "conversational", "phrase": "heyyy",                      "response": _R_GREET},
    {"category": "conversational", "phrase": "morning",                    "response": _R_GREET},
    {"category": "conversational", "phrase": "hello, how are you?",        "response": _R_GREET},
    {"category": "conversational", "phrase": "hi how are you",             "response": _R_GREET},
    {"category": "conversational", "phrase": "hey how are you doing",      "response": _R_GREET},
    {"category": "conversational", "phrase": "good morning!",              "response": _R_GREET},

    # ------------------------------------------------------------------ #
    # CONVERSATIONAL — Thanks / acknowledgment (25)                       #
    # ------------------------------------------------------------------ #
    {"category": "conversational", "phrase": "thanks",                     "response": _R_THANKS},
    {"category": "conversational", "phrase": "thank you",                  "response": _R_THANKS},
    {"category": "conversational", "phrase": "thank you so much",          "response": _R_THANKS},
    {"category": "conversational", "phrase": "thanks a lot",               "response": _R_THANKS},
    {"category": "conversational", "phrase": "cheers",                     "response": _R_THANKS},
    {"category": "conversational", "phrase": "appreciate it",              "response": _R_THANKS},
    {"category": "conversational", "phrase": "thanks!",                    "response": _R_THANKS},
    {"category": "conversational", "phrase": "thank you!",                 "response": _R_THANKS},
    {"category": "conversational", "phrase": "many thanks",                "response": _R_THANKS},
    {"category": "conversational", "phrase": "much appreciated",           "response": _R_THANKS},
    {"category": "conversational", "phrase": "thx",                        "response": _R_THANKS},
    {"category": "conversational", "phrase": "ty",                         "response": _R_THANKS},
    {"category": "conversational", "phrase": "thnks",                      "response": _R_THANKS},
    {"category": "conversational", "phrase": "thankyou",                   "response": _R_THANKS},
    {"category": "conversational", "phrase": "thank u",                    "response": _R_THANKS},
    {"category": "conversational", "phrase": "thanks so much",             "response": _R_THANKS},
    {"category": "conversational", "phrase": "that's helpful, thanks",     "response": _R_THANKS},
    {"category": "conversational", "phrase": "that helped, thank you",     "response": _R_THANKS},
    {"category": "conversational", "phrase": "ok thanks",                  "response": _R_THANKS},
    {"category": "conversational", "phrase": "ok thank you",               "response": _R_THANKS},
    {"category": "conversational", "phrase": "great, thanks",              "response": _R_THANKS},
    {"category": "conversational", "phrase": "perfect, thanks",            "response": _R_THANKS},
    {"category": "conversational", "phrase": "brilliant, cheers",          "response": _R_THANKS},
    {"category": "conversational", "phrase": "got it, thanks",             "response": _R_THANKS},
    {"category": "conversational", "phrase": "awesome, cheers",            "response": _R_THANKS},

    # ------------------------------------------------------------------ #
    # CONVERSATIONAL — Farewells (25)                                     #
    # ------------------------------------------------------------------ #
    {"category": "conversational", "phrase": "bye",                        "response": _R_BYE},
    {"category": "conversational", "phrase": "goodbye",                    "response": _R_BYE},
    {"category": "conversational", "phrase": "see you later",              "response": _R_BYE},
    {"category": "conversational", "phrase": "see ya",                     "response": _R_BYE},
    {"category": "conversational", "phrase": "bye bye",                    "response": _R_BYE},
    {"category": "conversational", "phrase": "cya",                        "response": _R_BYE},
    {"category": "conversational", "phrase": "farewell",                   "response": _R_BYE},
    {"category": "conversational", "phrase": "good night",                 "response": _R_BYE},
    {"category": "conversational", "phrase": "night",                      "response": _R_BYE},
    {"category": "conversational", "phrase": "i'm done",                   "response": _R_BYE},
    {"category": "conversational", "phrase": "that's all i needed",        "response": _R_BYE},
    {"category": "conversational", "phrase": "that's all, thanks",         "response": _R_BYE},
    {"category": "conversational", "phrase": "i'm good now",               "response": _R_BYE},
    {"category": "conversational", "phrase": "bye!",                       "response": _R_BYE},
    {"category": "conversational", "phrase": "goodbye!",                   "response": _R_BYE},
    {"category": "conversational", "phrase": "later",                      "response": _R_BYE},
    {"category": "conversational", "phrase": "laters",                     "response": _R_BYE},
    {"category": "conversational", "phrase": "catch you later",            "response": _R_BYE},
    {"category": "conversational", "phrase": "ttyl",                       "response": _R_BYE},
    {"category": "conversational", "phrase": "cheers, bye",                "response": _R_BYE},
    {"category": "conversational", "phrase": "thanks, bye",                "response": _R_BYE},
    {"category": "conversational", "phrase": "thank you, goodbye",         "response": _R_BYE},
    {"category": "conversational", "phrase": "ok bye",                     "response": _R_BYE},
    {"category": "conversational", "phrase": "alright, bye",               "response": _R_BYE},
    {"category": "conversational", "phrase": "toodles",                    "response": _R_BYE},

    # ------------------------------------------------------------------ #
    # CONVERSATIONAL — Meta / capability questions (25)                   #
    # ------------------------------------------------------------------ #
    {"category": "conversational", "phrase": "what can you do",            "response": _R_META},
    {"category": "conversational", "phrase": "what can you help me with",  "response": _R_META},
    {"category": "conversational", "phrase": "who are you",                "response": _R_META},
    {"category": "conversational", "phrase": "what are you",               "response": _R_META},
    {"category": "conversational", "phrase": "what is this",               "response": _R_META},
    {"category": "conversational", "phrase": "how does this work",         "response": _R_META},
    {"category": "conversational", "phrase": "what's this for",            "response": _R_META},
    {"category": "conversational", "phrase": "what do you do",             "response": _R_META},
    {"category": "conversational", "phrase": "are you a bot",              "response": _R_META},
    {"category": "conversational", "phrase": "are you a robot",            "response": _R_META},
    {"category": "conversational", "phrase": "are you an AI",              "response": _R_META},
    {"category": "conversational", "phrase": "are you human",              "response": _R_META},
    {"category": "conversational", "phrase": "what kind of questions can i ask", "response": _R_META},
    {"category": "conversational", "phrase": "can you help me",            "response": _R_META},
    {"category": "conversational", "phrase": "help",                       "response": _R_META},
    {"category": "conversational", "phrase": "i need help",                "response": _R_META},
    {"category": "conversational", "phrase": "what questions can you answer", "response": _R_META},
    {"category": "conversational", "phrase": "what topics do you cover",   "response": _R_META},
    {"category": "conversational", "phrase": "can you answer anything",    "response": _R_META},
    {"category": "conversational", "phrase": "what are your capabilities", "response": _R_META},
    {"category": "conversational", "phrase": "how do i use this",          "response": _R_META},
    {"category": "conversational", "phrase": "is anyone there",            "response": _R_META},
    {"category": "conversational", "phrase": "hello? is this working",     "response": _R_META},
    {"category": "conversational", "phrase": "am i talking to a real person", "response": _R_META},
    {"category": "conversational", "phrase": "what do you know",           "response": _R_META},

    # ------------------------------------------------------------------ #
    # RUDE — Insults and profanity directed at the bot (100)              #
    # ------------------------------------------------------------------ #
    {"category": "rude", "phrase": "fuck you",                                      "response": _R_RUDE1},
    {"category": "rude", "phrase": "fuck off",                                      "response": _R_RUDE2},
    {"category": "rude", "phrase": "this is fucking useless",                       "response": _R_RUDE1},
    {"category": "rude", "phrase": "what the fuck",                                 "response": _R_RUDE1},
    {"category": "rude", "phrase": "wtf",                                           "response": _R_RUDE1},
    {"category": "rude", "phrase": "you're fucking useless",                        "response": _R_RUDE2},
    {"category": "rude", "phrase": "fucking hell",                                  "response": _R_RUDE1},
    {"category": "rude", "phrase": "this is shit",                                  "response": _R_RUDE1},
    {"category": "rude", "phrase": "what a load of shit",                           "response": _R_RUDE1},
    {"category": "rude", "phrase": "bullshit",                                      "response": _R_RUDE1},
    {"category": "rude", "phrase": "this is bullshit",                              "response": _R_RUDE1},
    {"category": "rude", "phrase": "what bullshit",                                 "response": _R_RUDE1},
    {"category": "rude", "phrase": "you piece of shit",                             "response": _R_RUDE2},
    {"category": "rude", "phrase": "piece of crap",                                 "response": _R_RUDE2},
    {"category": "rude", "phrase": "this is crap",                                  "response": _R_RUDE1},
    {"category": "rude", "phrase": "what a load of crap",                           "response": _R_RUDE1},
    {"category": "rude", "phrase": "you're useless",                                "response": _R_RUDE2},
    {"category": "rude", "phrase": "you're stupid",                                 "response": _R_RUDE2},
    {"category": "rude", "phrase": "you're an idiot",                               "response": _R_RUDE2},
    {"category": "rude", "phrase": "you're dumb",                                   "response": _R_RUDE2},
    {"category": "rude", "phrase": "shut up",                                       "response": _R_RUDE3},
    {"category": "rude", "phrase": "shut the fuck up",                              "response": _R_RUDE3},
    {"category": "rude", "phrase": "piss off",                                      "response": _R_RUDE2},
    {"category": "rude", "phrase": "piss the fuck off",                             "response": _R_RUDE2},
    {"category": "rude", "phrase": "this is a waste of time",                       "response": _R_RUDE1},
    {"category": "rude", "phrase": "what a waste of time",                          "response": _R_RUDE1},
    {"category": "rude", "phrase": "utter garbage",                                 "response": _R_RUDE1},
    {"category": "rude", "phrase": "this is garbage",                               "response": _R_RUDE1},
    {"category": "rude", "phrase": "you're garbage",                                "response": _R_RUDE2},
    {"category": "rude", "phrase": "you suck",                                      "response": _R_RUDE2},
    {"category": "rude", "phrase": "this sucks",                                    "response": _R_RUDE1},
    {"category": "rude", "phrase": "you're terrible",                               "response": _R_RUDE2},
    {"category": "rude", "phrase": "you're awful",                                  "response": _R_RUDE2},
    {"category": "rude", "phrase": "i hate this",                                   "response": _R_RUDE1},
    {"category": "rude", "phrase": "i hate you",                                    "response": _R_RUDE3},
    {"category": "rude", "phrase": "this is pathetic",                              "response": _R_RUDE1},
    {"category": "rude", "phrase": "you're pathetic",                               "response": _R_RUDE2},
    {"category": "rude", "phrase": "what the hell",                                 "response": _R_RUDE1},
    {"category": "rude", "phrase": "what the hell is this",                         "response": _R_RUDE1},
    {"category": "rude", "phrase": "go to hell",                                    "response": _R_RUDE3},
    {"category": "rude", "phrase": "go fuck yourself",                              "response": _R_RUDE3},
    {"category": "rude", "phrase": "asshole",                                       "response": _R_RUDE2},
    {"category": "rude", "phrase": "you're an asshole",                             "response": _R_RUDE2},
    {"category": "rude", "phrase": "bastard",                                       "response": _R_RUDE2},
    {"category": "rude", "phrase": "you stupid bastard",                            "response": _R_RUDE2},
    {"category": "rude", "phrase": "crap answer",                                   "response": _R_RUDE1},
    {"category": "rude", "phrase": "terrible answer",                               "response": _R_RUDE1},
    {"category": "rude", "phrase": "awful answer",                                  "response": _R_RUDE1},
    {"category": "rude", "phrase": "worst answer ever",                             "response": _R_RUDE1},
    {"category": "rude", "phrase": "that's wrong you idiot",                        "response": _R_RUDE1},
    {"category": "rude", "phrase": "are you stupid",                                "response": _R_RUDE2},
    {"category": "rude", "phrase": "are you dumb",                                  "response": _R_RUDE2},
    {"category": "rude", "phrase": "how are you this dumb",                         "response": _R_RUDE2},
    {"category": "rude", "phrase": "you're beyond useless",                         "response": _R_RUDE2},
    {"category": "rude", "phrase": "completely useless",                            "response": _R_RUDE2},
    {"category": "rude", "phrase": "totally useless",                               "response": _R_RUDE2},
    {"category": "rude", "phrase": "absolutely useless",                            "response": _R_RUDE2},
    {"category": "rude", "phrase": "this is absolutely ridiculous",                 "response": _R_RUDE1},
    {"category": "rude", "phrase": "this is a joke",                                "response": _R_RUDE1},
    {"category": "rude", "phrase": "what a joke",                                   "response": _R_RUDE1},
    {"category": "rude", "phrase": "you're a joke",                                 "response": _R_RUDE2},
    {"category": "rude", "phrase": "what the fuck is wrong with you",               "response": _R_RUDE1},
    {"category": "rude", "phrase": "fucking idiot",                                 "response": _R_RUDE2},
    {"category": "rude", "phrase": "you fucking idiot",                             "response": _R_RUDE2},
    {"category": "rude", "phrase": "stupid bot",                                    "response": _R_RUDE1},
    {"category": "rude", "phrase": "dumb bot",                                      "response": _R_RUDE1},
    {"category": "rude", "phrase": "useless bot",                                   "response": _R_RUDE2},
    {"category": "rude", "phrase": "piece of shit bot",                             "response": _R_RUDE2},
    {"category": "rude", "phrase": "this bot is crap",                              "response": _R_RUDE1},
    {"category": "rude", "phrase": "this chatbot is useless",                       "response": _R_RUDE2},
    {"category": "rude", "phrase": "this chatbot sucks",                            "response": _R_RUDE1},
    {"category": "rude", "phrase": "i can't believe how bad this is",               "response": _R_RUDE1},
    {"category": "rude", "phrase": "this is so bad",                                "response": _R_RUDE1},
    {"category": "rude", "phrase": "so fucking bad",                                "response": _R_RUDE1},
    {"category": "rude", "phrase": "absolutely fucking useless",                    "response": _R_RUDE2},
    {"category": "rude", "phrase": "you're wasting my time",                        "response": _R_RUDE1},
    {"category": "rude", "phrase": "stop wasting my time",                          "response": _R_RUDE1},
    {"category": "rude", "phrase": "just give me a real answer",                    "response": _R_RUDE1},
    {"category": "rude", "phrase": "give me a proper fucking answer",               "response": _R_RUDE1},
    {"category": "rude", "phrase": "what kind of answer is that",                   "response": _R_RUDE1},
    {"category": "rude", "phrase": "that's a shit answer",                          "response": _R_RUDE1},
    {"category": "rude", "phrase": "that's a fucking shit answer",                  "response": _R_RUDE1},
    {"category": "rude", "phrase": "you're not even trying",                        "response": _R_RUDE2},
    {"category": "rude", "phrase": "you're hopeless",                               "response": _R_RUDE2},
    {"category": "rude", "phrase": "you're completely hopeless",                    "response": _R_RUDE2},
    {"category": "rude", "phrase": "this whole thing is a mess",                    "response": _R_RUDE1},
    {"category": "rude", "phrase": "what a disaster",                               "response": _R_RUDE1},
    {"category": "rude", "phrase": "this is the worst chatbot ever",                "response": _R_RUDE1},
    {"category": "rude", "phrase": "i give up, you're useless",                     "response": _R_RUDE2},
    {"category": "rude", "phrase": "whoever built this is an idiot",                "response": _R_RUDE1},
    {"category": "rude", "phrase": "this AI is broken",                             "response": _R_RUDE1},
    {"category": "rude", "phrase": "get me a real person",                          "response": _R_RUDE2},
    {"category": "rude", "phrase": "i want to speak to a human",                    "response": _R_RUDE2},
    {"category": "rude", "phrase": "this is stupid",                                "response": _R_RUDE1},
    {"category": "rude", "phrase": "that's dumb",                                   "response": _R_RUDE1},
    {"category": "rude", "phrase": "that's a dumb answer",                          "response": _R_RUDE1},
    {"category": "rude", "phrase": "you're winding me up",                          "response": _R_RUDE1},
    {"category": "rude", "phrase": "are you taking the piss",                       "response": _R_RUDE1},
    {"category": "rude", "phrase": "you're having a laugh",                         "response": _R_RUDE1},
    {"category": "rude", "phrase": "this is doing my head in",                      "response": _R_RUDE1},
    {"category": "rude", "phrase": "what the actual fuck",                          "response": _R_RUDE1},
    {"category": "rude", "phrase": "absolute bollocks",                             "response": _R_RUDE1},
    {"category": "rude", "phrase": "what a load of bollocks",                       "response": _R_RUDE1},
    {"category": "rude", "phrase": "you're talking bollocks",                       "response": _R_RUDE1},
]


def seed():
    with app.app_context():
        inserted = 0
        for entry in PHRASES:
            existing = GlobalPhrase.query.filter_by(phrase=entry["phrase"]).first()
            if existing:
                print(f"  [skip] already exists: {entry['phrase']!r}")
                continue

            gp = GlobalPhrase(
                category=entry["category"],
                phrase=entry["phrase"],
                response=entry["response"],
            )
            db.session.add(gp)
            db.session.flush()  # populate gp.id before embedding

            embed_global_phrase(gp.id, gp.phrase, gp.category, gp.response)
            inserted += 1
            print(f"  [ok] ({entry['category']}) {entry['phrase']!r}")

        db.session.commit()
        print(f"\nDone. {inserted} phrase(s) inserted.")


if __name__ == "__main__":
    seed()
