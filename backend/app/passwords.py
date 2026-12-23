"""Passwords are stored as a hash (Argon2): it can be checked, but never read back."""
import asyncio

from argon2 import PasswordHasher

_hasher = PasswordHasher()


async def hash_password(password: str) -> str:
    # Slow on purpose, so it runs in a thread and other requests go on.
    return await asyncio.to_thread(_hasher.hash, password)
