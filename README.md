# rolling-hash-rsync

rsync-style delta transfer. The base file is cut into fixed blocks, and each block gets a cheap rolling
checksum plus a strong hash. The other side slides a window of the same size over its own file one byte at
a time, updating the weak checksum in constant time, and only computes the strong hash when the weak one
matches a block. A match becomes a copy instruction; everything else is sent as literal bytes.

## Layout

```
deltasync/sync.py      weak_checksum, rolling_checksum_at, strong_checksum, signature, delta, apply
tests/test_sync.py     rolling against recomputation, identical files, small edits, unrelated files, errors
demo.py                a 300 KB file with three edits, then a block-size sweep
```

## Run it

```
python3 -m pytest -q
python3 demo.py
```

## Real output

```
base file 299993 bytes
target file 300040 bytes, three edits

  signature: 293 blocks in 0.038 s
  delta: 293 operations (289 copies, 4 literal runs) in 0.033 s
  literal bytes sent 4104 of 300040  (1.4 percent)
  reconstruction exact: True

block size trade-off on the same pair
   block    ops  copies  literal bytes  seconds
     256   1172    1168           1032    0.060
    1024    293     289           4104    0.061
    4096     74      70          13320    0.065
   16384     19      15          54280    0.084
```

Tests:

```
.......                                                                  [100%]
7 passed in 0.01s
```

## What the numbers say

- Three edits in a 300 KB file produce a delta of 293 operations: 289 copies and 4 literal runs of 4104
  bytes, which is 1.4 percent of the target. The reconstruction is byte-identical, which the demo asserts.
- The block size trades instruction count against literal bytes: 256-byte blocks send 1032 literal bytes in
  1172 operations, 16384-byte blocks send 54280 literal bytes in 19 operations. Smaller blocks resynchronise
  faster after an edit and cost more bookkeeping.
- The rolling checksum matches a fresh recomputation at every offset, which is the property the whole
  scheme depends on and the one a sign error in the update formula would break.
- Unrelated files produce only literal operations: the weak checksum is cheap, but the strong hash still has
  to agree, so a collision alone does not create a false copy.

## Limits

- Fixed-size blocks only. Real rsync uses content-defined chunking, so an insertion near the start does not
  shift every following block boundary. Here a single inserted byte costs one block of literals and then
  the blocks line up again, which the demo shows in its literal count.
- Everything is held in memory as `bytes`. There is no streaming signature, no windowed apply, no network
  protocol.
- The weak checksum is Adler-32 shaped and the strong one is 8 bytes of BLAKE2b. Eight bytes is plenty for
  this purpose but it is not a collision-proof guarantee.
- Literal runs are sent uncompressed. Real implementations compress them.
- One bug worth naming: when the window ended exactly at the end of the target, the rolling update read one
  byte past the buffer. `test_unrelated_files_are_all_literal` caught it; the update is now skipped on the
  final step.
