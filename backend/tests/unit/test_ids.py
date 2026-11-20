"""UUIDv7 identifier properties (T0.3 baseline; T1.2 expands)."""

from __future__ import annotations

import uuid

from agora.core import ids


def test_new_id_is_uuid7() -> None:
    u = uuid.UUID(ids.new_id())
    assert ids.is_uuid7(u)


def test_new_ids_are_unique() -> None:
    a = {ids.new_id() for _ in range(500)}
    assert len(a) == 500


def test_timestamp_monotonic_within_clock() -> None:
    first = uuid.UUID(ids.new_id())
    # busy-spin ~5ms so the millisecond counter must advance
    import time

    deadline = time.time() + 0.005
    while time.time() < deadline:
        pass
    second = uuid.UUID(ids.new_id())
    assert ids.timestamp_ms(second) >= ids.timestamp_ms(first)


def test_timestamp_close_to_now() -> None:
    import time

    u = uuid.UUID(ids.new_id())
    assert abs(time.time() - ids.timestamp_ms(u) / 1000.0) < 5.0


def test_version_and_variant_bits() -> None:
    for _ in range(20):
        u = uuid.UUID(ids.new_id())
        assert (u.int >> 76) & 0xF == 7
        assert (u.int >> 62) & 0x3 == 0b10
