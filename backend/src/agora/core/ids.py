"""UUIDv7 identifiers (spec §5, T1.2).

Stable in this file: `new_id()` returns a time-ordered UUIDv7 string.
T1.2 will add ordering-scope documentation and full contract tests.
"""

from __future__ import annotations

import os
import time
import uuid
from typing import cast


def _stdlib_uuid7() -> uuid.UUID | None:
    """uuid.uuid7 on Python >= 3.14, else None (3.12/3.13 use the fallback)."""
    fn = getattr(uuid, "uuid7", None)
    if fn is None:
        return None
    return cast(uuid.UUID, fn())


def _uuid7_fallback() -> uuid.UUID:
    """RFC 9562 version 7 UUID for interpreters without uuid.uuid7 (3.12/3.13).

    Layout (128 bits), assembled directly as the 128-bit int:
      [48-bit unix ms timestamp][4-bit version=0111][12-bit rand_a][2-bit variant=10][62-bit rand_b]
    """
    timestamp_ms = int(time.time() * 1000) & 0xFFFFFFFFFFFF
    rand_a = int.from_bytes(os.urandom(2), "big") & 0x0FFF
    rand_b = int.from_bytes(os.urandom(8), "big") & 0x07FFFFFFFFFFFFFF

    value = timestamp_ms << 80  # bits 127..80
    value |= 0x7 << 76  # bits 79..76 = version 0111
    value |= rand_a << 64  # bits 75..64
    value |= 0b10 << 62  # bits 63..62 = RFC 4122 variant
    value |= rand_b  # bits 61..0
    return uuid.UUID(int=value)


def new_id() -> str:
    """New UUIDv7 identifier as a string (time-ordered within a host clock)."""
    u = _stdlib_uuid7()
    if u is not None:
        return str(u)
    return str(_uuid7_fallback())


def _version_of(u: uuid.UUID) -> int:
    return (u.int >> 76) & 0xF


def _variant_of(u: uuid.UUID) -> str:
    top = (u.int >> 62) & 0x3  # RFC 9562 variant occupies bits 63..62
    if top == 0b10:
        return "rfc4122"
    if top == 0b11:
        return "reserved"
    return "microsoft"


def timestamp_ms(u: uuid.UUID) -> int:
    """Extract the 48-bit unix-ms timestamp from a UUIDv7."""
    return (u.int >> 80) & 0xFFFFFFFFFFFF


def is_uuid7(u: uuid.UUID) -> bool:
    """True if `u` has version 7 and the RFC 4122 variant."""
    return _version_of(u) == 7 and _variant_of(u) == "rfc4122"
