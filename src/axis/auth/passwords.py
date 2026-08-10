"""Password hashing with the maintained Argon2 implementation.

argon2id is the OWASP-recommended default for new applications: it is
memory-hard, has a tunable cost, and resists the GPU-acceleration attacks
that have eroded bcrypt's safety margin.

:func:`needs_rehash` enables transparent cost upgrades over time without
breaking existing logins: after a successful :func:`verify_password`, the
caller can re-hash and persist if this returns ``True``.
"""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65_536,
    parallelism=4,
)


def hash_password(plaintext: str) -> str:
    """Return the argon2id hash for ``plaintext``."""
    return _hasher.hash(plaintext)


def verify_password(plaintext: str, hashed: str) -> bool:
    """Return ``True`` iff ``plaintext`` is the correct password for ``hashed``."""
    try:
        return _hasher.verify(hashed, plaintext)
    except VerificationError:
        return False


def needs_rehash(hashed: str) -> bool:
    """Return ``True`` if ``hashed`` should be re-hashed with current parameters."""
    try:
        return _hasher.check_needs_rehash(hashed)
    except VerificationError:
        return True
