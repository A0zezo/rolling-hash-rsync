"""rsync-style delta transfer: a rolling weak checksum to find candidates, a strong hash to confirm them.

The sender's file is cut into fixed blocks and each block gets a cheap rolling checksum plus a strong hash.
The receiver slides a window of the same size over its own file one byte at a time, updating the weak
checksum in constant time, and only computes the strong hash when the weak one matches a block. A match
becomes a copy instruction; everything else is sent as literal bytes. The rolling checksum is Adler-32
shaped, so a byte leaving the window and a byte entering it are all it takes to move one step.
"""
from __future__ import annotations

import hashlib

MASK = 0xFFFFFFFF
MODULUS = 0xFFFFFFFF


def _window_state(window: bytes):
    total = 0
    weighted = 0
    length = len(window)
    for position, byte in enumerate(window):
        total = (total + byte) % MODULUS
        weighted = (weighted + (length - position) * byte) % MODULUS
    return total, weighted


def weak_checksum(data: bytes) -> int:
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("weak_checksum takes bytes")
    total, weighted = _window_state(bytes(data))
    return ((weighted & MASK) << 32) | (total & MASK)


def rolling_checksum_at(data: bytes, offset: int, length: int) -> int:
    if length < 1:
        raise ValueError("length must be at least 1")
    if offset < 0 or offset + length > len(data):
        raise ValueError("window runs outside the buffer")
    return weak_checksum(data[offset:offset + length])


def strong_checksum(data: bytes) -> bytes:
    return hashlib.blake2b(bytes(data), digest_size=8).digest()


def signature(base: bytes, block_size: int = 1024):
    if block_size < 1:
        raise ValueError("block_size must be at least 1")
    blocks = []
    weak_index = {}
    for offset in range(0, len(base), block_size):
        chunk = base[offset:offset + block_size]
        weak = weak_checksum(chunk)
        block = {"index": len(blocks), "offset": offset, "length": len(chunk), "strong": strong_checksum(chunk)}
        blocks.append(block)
        weak_index.setdefault(weak, []).append(block["index"])
    return {"block_size": block_size, "blocks": blocks, "weak": weak_index, "length": len(base)}


def delta(base: bytes, target: bytes, block_size: int = 1024, blocks=None):
    if block_size < 1:
        raise ValueError("block_size must be at least 1")
    signature_data = blocks if blocks is not None else signature(base, block_size)
    index = signature_data["weak"]
    ops = []
    if not target:
        return ops
    if len(target) < block_size or not base:
        return [("data", bytes(target))]
    total, weighted = _window_state(target[:block_size])
    position = 0
    literal = bytearray()
    while position + block_size <= len(target):
        weak = ((weighted & MASK) << 32) | (total & MASK)
        candidates = index.get(weak)
        matched = None
        if candidates:
            strong = strong_checksum(target[position:position + block_size])
            for candidate in candidates:
                block = signature_data["blocks"][candidate]
                if block["length"] == block_size and block["strong"] == strong:
                    matched = block
                    break
        if matched is not None:
            if literal:
                ops.append(("data", bytes(literal)))
                literal.clear()
            ops.append(("copy", matched["index"]))
            position += block_size
            if position + block_size <= len(target):
                total, weighted = _window_state(target[position:position + block_size])
            continue
        literal.append(target[position])
        if position + block_size < len(target):
            outgoing = target[position]
            incoming = target[position + block_size]
            total = (total - outgoing + incoming) % MODULUS
            weighted = (weighted - block_size * outgoing + total) % MODULUS
        position += 1
    if position < len(target):
        literal.extend(target[position:])
    if literal:
        ops.append(("data", bytes(literal)))
    return ops


def apply(base: bytes, ops, block_size: int = 1024) -> bytes:
    if block_size < 1:
        raise ValueError("block_size must be at least 1")
    out = bytearray()
    for kind, value in ops:
        if kind == "copy":
            offset = value * block_size
            chunk = base[offset:offset + block_size]
            if not chunk:
                raise ValueError(f"copy of block {value} is outside the base file")
            out.extend(chunk)
        elif kind == "data":
            out.extend(value)
        else:
            raise ValueError(f"unknown operation {kind!r}")
    return bytes(out)
