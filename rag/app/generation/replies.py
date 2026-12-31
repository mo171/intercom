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
    reply = reply.strip()
    rest = reply.replace(name(persona.business), "").replace(name(persona.agent), "")
    if not reply or len(reply) > LONGEST or RISKY.search(rest):
        return fixed_reply(kind, persona)
    return reply
