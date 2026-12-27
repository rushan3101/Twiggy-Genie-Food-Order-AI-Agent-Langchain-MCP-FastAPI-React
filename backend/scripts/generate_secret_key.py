"""Generate a cryptographically secure JWT SECRET_KEY.

Usage:
    python scripts/generate_secret_key.py
"""

import secrets


def generate_secret_key(nbytes: int = 48) -> str:
    return secrets.token_urlsafe(nbytes)


if __name__ == "__main__":
    key = generate_secret_key()
    print(f"SECRET_KEY={key}")
