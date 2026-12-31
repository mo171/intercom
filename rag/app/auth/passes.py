"""
Passes: short notes, signed by the website, that say what one request may do.

    header   {"alg": "EdDSA", "kid": "dev-1"}            which key signed it
    claims   {"iss": "movindesk", "aud": "rag",
              "wid": "<workspace id>", "groups": ["everyone"],
              "purpose": "answer",                       a chat pass can't index files
              "jti": "<request id>", "iat": ..., "exp": 60 seconds later}

The website signs with a PRIVATE key (packages/rag/src/pass.ts). This service holds only the
PUBLIC one: it can check a pass, and nobody who breaks in here can make one.

The workspace comes from the pass and from nowhere else: no request body has a field for it.
Anyone who steals a pass can use it until it expires, so it lives for one minute and only
travels between our servers.
"""

import base64
import binascii
import re
from dataclasses import dataclass
from typing import Literal, get_args
from uuid import UUID

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from app.store.scope import Scope

ALGORITHM = "EdDSA"
ISSUER, AUDIENCE = "movindesk", "rag"
LONGEST = 120  # seconds. A pass that claims to live longer is refused, whoever signed it
LEEWAY = 5  # seconds two servers' clocks may differ
GROUP = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
REQUEST_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

Purpose = Literal["answer", "suggest", "ingest"]


class InvalidPass(Exception):
    """Expired, tampered with, signed by someone else, or not a pass at all."""


@dataclass(frozen=True)
class Pass:
    scope: Scope
    purpose: Purpose
    request_id: str


def public_keys(value: str) -> dict[str, Ed25519PublicKey]:
    """"dev-1:<base64url>,dev-2:<base64url>" → id → key. Two at once while keys change."""
    keys = {}
    for entry in filter(None, (part.strip() for part in value.split(","))):
        id_, _, encoded = entry.partition(":")
        try:
            raw = base64.b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_",
                                   validate=True)
            keys[id_] = Ed25519PublicKey.from_public_bytes(raw)
        except (binascii.Error, ValueError) as error:
            raise ValueError("RAG_PUBLIC_KEYS: each key must look like <id>:<public>") from error
        if not id_:
            raise ValueError("RAG_PUBLIC_KEYS: each key must look like <id>:<public>")
    if not keys:
        raise ValueError("RAG_PUBLIC_KEYS holds no key")
    return keys


class PassReader:
    def __init__(self, keys: dict[str, Ed25519PublicKey]):
        self.keys = keys

    def read(self, token: str) -> Pass:
        """The pass, if every part of it can be trusted. Raises InvalidPass otherwise."""
        try:
            key = self.keys.get(jwt.get_unverified_header(token).get("kid"))
            if key is None:
                raise InvalidPass("signed with a key we don't know")
            # algorithms: ours only. A token's own header must never choose ("none", HS256
            # with the public key as its secret).
            claims = jwt.decode(
                token, key, algorithms=[ALGORITHM], issuer=ISSUER, audience=AUDIENCE,
                leeway=LEEWAY, options={"require": ["exp", "iat", "iss", "aud", "jti"]})
        except jwt.InvalidTokenError as error:
            raise InvalidPass(str(error)) from error
        return Pass(scope=Scope(self._workspace(claims), self._groups(claims)),
                    purpose=self._purpose(claims), request_id=self._request_id(claims))

    @staticmethod
    def _workspace(claims: dict) -> UUID:
        if claims["exp"] - claims["iat"] > LONGEST:
            raise InvalidPass("lives too long")
        try:
            return UUID(claims["wid"])
        except (KeyError, ValueError, TypeError, AttributeError) as error:
            raise InvalidPass("names no workspace") from error

    @staticmethod
    def _groups(claims: dict) -> tuple[str, ...]:
        groups = claims.get("groups")
        if not isinstance(groups, list) or not 0 < len(groups) <= 50 or not all(
                isinstance(g, str) and GROUP.match(g) for g in groups):
            raise InvalidPass("names no groups")
        return tuple(groups)

    @staticmethod
    def _purpose(claims: dict) -> Purpose:
        if claims.get("purpose") not in get_args(Purpose):
            raise InvalidPass("has no purpose we know")
        return claims["purpose"]

    @staticmethod
    def _request_id(claims: dict) -> str:
        if not REQUEST_ID.match(claims["jti"]):
            raise InvalidPass("has no usable request id")
        return claims["jti"]
