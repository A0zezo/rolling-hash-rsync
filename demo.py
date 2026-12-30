"""A 300 KB file with a few edits: how big is the delta, and how fast is it to find."""
import random
import time

from deltasync import apply, delta, signature

rng = random.Random(0)
words = [b"alpha", b"beta", b"gamma", b"delta", b"epsilon", b"zeta", b"theta"]
base = b" ".join(rng.choice(words) for _ in range(50000))
print(f"base file {len(base)} bytes")

target = bytearray(base)
target[10000:10010] = b"REPLACED10"
target[150000:150000] = b" an inserted sentence with several words in it "
target[250000:250100] = b"x" * 100
target = bytes(target)
print(f"target file {len(target)} bytes, three edits")

start = time.perf_counter()
sig = signature(base, block_size=1024)
signature_seconds = time.perf_counter() - start
start = time.perf_counter()
ops = delta(base, target, block_size=1024, blocks=sig)
delta_seconds = time.perf_counter() - start
rebuilt = apply(base, ops, 1024)

copies = sum(1 for kind, _ in ops if kind == "copy")
literal = sum(len(value) for kind, value in ops if kind == "data")
literal_ops = sum(1 for kind, _ in ops if kind == "data")
print()
print(f"  signature: {len(sig['blocks'])} blocks in {signature_seconds:.3f} s")
print(f"  delta: {len(ops)} operations ({copies} copies, {literal_ops} literal runs) in {delta_seconds:.3f} s")
print(f"  literal bytes sent {literal} of {len(target)}  ({literal / len(target) * 100:.1f} percent)")
print(f"  reconstruction exact: {rebuilt == target}")

print()
print("block size trade-off on the same pair")
print(f"  {'block':>6} {'ops':>6} {'copies':>7} {'literal bytes':>14} {'seconds':>8}")
for block_size in (256, 1024, 4096, 16384):
    start = time.perf_counter()
    ops = delta(base, target, block_size=block_size)
    seconds = time.perf_counter() - start
    copies = sum(1 for kind, _ in ops if kind == "copy")
    literal = sum(len(value) for kind, value in ops if kind == "data")
    assert apply(base, ops, block_size) == target
    print(f"  {block_size:>6} {len(ops):>6} {copies:>7} {literal:>14} {seconds:>8.3f}")
