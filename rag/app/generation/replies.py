"""Short replies that need no documents: small talk, and "I can only help with...".

The model writes them, in the visitor's language. They may not state a fact, so one that has a
number, a link or HTML in it is replaced by a fixed sentence."""

import re

from app.generation.generator import Kind
from app.generation.prompts import Persona, name

LONGEST = 400
RISKY = re.compile(r"\d|https?:|www\.|@|[<>\[\]]|%", re.IGNORECASE)


def fixed_reply(kind: Kind, persona: Persona) -> str:
    business = name(persona.business)
    if kind == "small_talk":
        return f"Hello! How can I help you with {business}?"
    return f"I can only help with questions about {business}. What would you like to know?"


def short_reply(kind: Kind, reply: str, persona: Persona) -> str:
    reply = " ".join(reply.replace("\\n", " ").split())
    rest = reply.replace(name(persona.business), "").replace(name(persona.agent), "")
    if not reply or len(reply) > LONGEST or RISKY.search(rest):
        return fixed_reply(kind, persona)
    return reply


# Only whole messages made of these words, so "thanks, but where is my order?" isn't one
HELLO = r"hi+|hello|hey+|hiya|good (?:morning|afternoon|evening)|namaste|नमस्ते|नमस्कार"
THANKS = (r"thanks?|thank you|thankyou|thx|ty|cheers|great|perfect|awesome|cool|nice|ok(?:ay)?|"
          r"got it|so much|a lot|very much|that helped|bye|goodbye|see you|"
          r"shukriya|dhanyavaad|dhanyawad|धन्यवाद|शुक्रिया")
PLEASANTRY = re.compile(
    rf"(?:\s*(?:{HELLO}|{THANKS}|there|again|you)\b[\s,.!👍🙏😊🙂]*)+", re.IGNORECASE)
GREETING = re.compile(rf"\s*(?:{HELLO})\b", re.IGNORECASE)


def without_model(message: str, persona: Persona) -> str | None:
    """A reply to a plain "hi" or "thanks" when no model can be reached. None: it's more than
    that, and a person should see it."""
    if not PLEASANTRY.fullmatch(message.strip()):
        return None
    if GREETING.match(message):
        return fixed_reply("small_talk", persona)
    return "You're welcome! Is there anything else I can help you with?"
