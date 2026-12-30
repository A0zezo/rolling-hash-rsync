import random

import pytest

from deltasync import apply, delta, rolling_checksum_at, signature, strong_checksum, weak_checksum


def test_rolling_checksum_matches_recomputation():
    rng = random.Random(0)
    data = bytes(rng.randrange(256) for _ in range(400))
    block = 32
    total, weighted = 0, 0
    from deltasync.sync import MODULUS, _window_state
    total, weighted = _window_state(data[:block])
    for position in range(0, len(data) - block):
        rolling = ((weighted & 0xFFFFFFFF) << 32) | (total & 0xFFFFFFFF)
        assert rolling == rolling_checksum_at(data, position, block)
        outgoing = data[position]
        incoming = data[position + block]
        total = (total - outgoing + incoming) % MODULUS
        weighted = (weighted - block * outgoing + total) % MODULUS


def test_signature_shape():
    sig = signature(b"abcdefghij", block_size=4)
    assert sig["block_size"] == 4
    assert [block["length"] for block in sig["blocks"]] == [4, 4, 2]
    assert strong_checksum(b"abcd") == sig["blocks"][0]["strong"]
    assert weak_checksum(b"abcd") in sig["weak"]


def test_identical_files_become_copies():
    rng = random.Random(1)
    base = bytes(rng.randrange(256) for _ in range(2048))
    ops = delta(base, base, block_size=256)
    assert all(kind == "copy" for kind, _ in ops)
    assert apply(base, ops, 256) == base


def test_small_edit_round_trip():
    rng = random.Random(2)
    base = bytes(rng.randrange(256) for _ in range(4096))
    target = bytearray(base)
    target[1000:1010] = b"0123456789"
    target[2000:2000] = b"inserted bytes"
    target = bytes(target)
    ops = delta(base, target, block_size=128)
    assert apply(base, ops, 128) == target
    copies = sum(1 for kind, _ in ops if kind == "copy")
    assert copies > 20


def test_unrelated_files_are_all_literal():
    rng = random.Random(3)
    base = bytes(rng.randrange(256) for _ in range(1024))
    target = bytes(rng.randrange(256) for _ in range(1024))
    ops = delta(base, target, block_size=64)
    assert apply(base, ops, 64) == target
    assert all(kind == "data" for kind, _ in ops)


def test_short_target_and_empty_inputs():
    assert apply(b"x" * 10, delta(b"x" * 10, b"abc", block_size=8), 8) == b"abc"
    assert delta(b"", b"abc", block_size=4) == [("data", b"abc")]
    assert delta(b"abc", b"", block_size=4) == []
    assert apply(b"abc", [], 4) == b""


def test_validation():
    with pytest.raises(TypeError):
        weak_checksum("string")
    with pytest.raises(ValueError):
        signature(b"abc", block_size=0)
    with pytest.raises(ValueError):
        rolling_checksum_at(b"abc", 0, 0)
    with pytest.raises(ValueError):
        rolling_checksum_at(b"abc", 1, 5)
    with pytest.raises(ValueError):
        apply(b"abc", [("copy", 5)], block_size=4)
    with pytest.raises(ValueError):
        apply(b"abc", [("magic", b"x")], block_size=4)
