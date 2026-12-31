"""
Development only: make a key pair, or a pass to call a local server with.

    uv run python scripts/dev_pass.py keys dev-1
    uv run python scripts/dev_pass.py pass <workspace id> [answer|suggest|ingest]

`pass` signs with RAG_SIGNING_KEY from the environment or ../apps/web/.env.local, and prints
only the pass. The service itself never holds a private key.
"""

import base64
import os
import sys
import time
from pathlib import Path
from uuid import uuid4

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

WEB_ENV = Path(__file__).resolve().parents[2] / "apps" / "web" / ".env.local"


def encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def make_keys(id_: str) -> tuple[str, str]:
    """(RAG_SIGNING_KEY for the website, RAG_PUBLIC_KEYS for this service)"""
    key = Ed25519PrivateKey.generate()
    public = encode(key.public_key().public_bytes_raw())
    return f"{id_}:{encode(key.private_bytes_raw())}:{public}", f"{id_}:{public}"


def sign_pass(signing_key: str, workspace_id: str, purpose: str = "answer", **changed) -> str:
    """What packages/rag/src/pass.ts makes. `changed` replaces claims, for the tests."""
    id_, private, _ = signing_key.split(":")
    now = int(time.time())
    claims = {"iss": "movindesk", "aud": "rag", "wid": workspace_id, "purpose": purpose,
              "groups": ["everyone"], "jti": str(uuid4()), "iat": now, "exp": now + 60}
    claims = {k: v for k, v in (claims | changed).items() if v is not None}
    return jwt.encode(claims, Ed25519PrivateKey.from_private_bytes(decode(private)), "EdDSA",
                      headers={"kid": id_})


def signing_key() -> str:
    if key := os.environ.get("RAG_SIGNING_KEY"):
        return key
    for line in WEB_ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith("RAG_SIGNING_KEY="):
            return line.partition("=")[2].strip().strip('"')
    raise SystemExit(f"RAG_SIGNING_KEY is not in the environment or in {WEB_ENV}")


def main(args: list[str]) -> None:
    match args:
        case ["keys", id_]:
            private, public = make_keys(id_)
            print(f"website:  RAG_SIGNING_KEY={private}\nrag:      RAG_PUBLIC_KEYS={public}")
        case ["pass", workspace_id]:
            print(sign_pass(signing_key(), workspace_id))
        case ["pass", workspace_id, "answer" | "suggest" | "ingest" as purpose]:
            print(sign_pass(signing_key(), workspace_id, purpose))
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
