"""The two keys Phoenix needs on your computer:   uv run python scripts/phoenix_keys.py >> .env

PHOENIX_SECRET signs its sessions. PHOENIX_API_KEY lets our code send results to it."""

import secrets

for name in ("PHOENIX_SECRET", "PHOENIX_API_KEY"):
    print(f"{name}=a1{secrets.token_hex(24)}")  # it wants a letter, a digit and 32 characters
