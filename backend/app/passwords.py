"""Passwords are stored as a hash (Argon2): it can be checked, but never read back."""
import asyncio
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_hasher = PasswordHasher()
# Checked when there's no such person, so that it takes as long as a real check.
_NOBODYS_HASH = _hasher.hash(secrets.token_urlsafe())


async def hash_password(password: str) -> str:
    # Slow on purpose, so it runs in a thread and other requests go on.
    return await asyncio.to_thread(_hasher.hash, password)


async def password_matches(password: str, password_hash: str | None) -> bool:
    """`password_hash` is None when there's no such person."""
    # JSON can hold half a character, which can't be encoded normally. No stored password has one.
    typed = password.encode(errors="surrogatepass")
    try:
        return await asyncio.to_thread(_hasher.verify, password_hash or _NOBODYS_HASH, typed)
    except VerifyMismatchError:
        return False
