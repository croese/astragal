# astragal — randomness, seeds and draws

How astragal turns a seed into dice, so that any roll can be repeated and checked.
The code is in [`src/astragal/rng.py`](../src/astragal/rng.py); the decisions behind it
are in [design.md](design.md#reproducible-rolls).

## In one paragraph

A **seed** is a piece of text. From it, the generator makes a numbered sequence of
**draws**: draw 0, draw 1, draw 2, … Each draw is a huge random-looking number computed
*only* from the seed and its number, by hashing them with SHA-256. Each die takes the
next draw and turns it into a face. So the same seed always gives the same dice, on any
computer and any Python version, and someone who doesn't know the seed can't predict
them.

## Seeds

- A seed is any **non-empty string**. Fresh seeds are 32 hex characters from Python's
  `secrets` module (128 random bits), e.g. `9f2c41d07a3e...`. A seed you choose works
  just as well: `"astragal"`, `"session-12-roll-3"`, even `"🎲"`.
- **Whoever knows the seed knows the dice.** For fair play-by-post games, the seed must
  stay secret until after the roll. Publishing a hash of the seed first and revealing it
  afterwards ("commit-reveal") is a planned addition.
- A seed is text, but the generator hashes bytes, so it's encoded as **UTF-8** first.
  That encoding is part of the specification, so `"🎲"` means the same bytes everywhere.

## Which seed a roll uses

Every roll has its own seed, which goes into its record. A roller picks it like this:

1. **A seed passed to the roll** is used as it is:
   `roller.roll_record("3d6", seed="astragal")`.
2. Otherwise, **a roller made with a seed** derives one per roll, by counting:
   `Roller(seed="session")` rolls with `"session/0"`, `"session/1"`, `"session/2"`, …
   Every roll that derives a seed advances the count, even one whose formula turns out
   to be invalid, so the numbering follows the order of calls. The CLI's `--seed` works
   this way: its first formula uses `"<seed>/0"`, the next `"<seed>/1"`.
3. Otherwise, **a fresh seed** from `secrets`.

Because the record holds the roll's actual seed (`"session/1"`, not `"session"`), any
single roll can be repeated or verified on its own, and the counting scheme itself never
needs to be stored or versioned.

## Draws

Draw number `i` (the **counter**) for a seed is computed from these bytes:

| Part | Bytes | Why |
|---|---|---|
| Label | `astragal/sha256-ctr/1` then a `00` byte | Keeps these hashes apart from any other SHA-256 use of the same seed |
| Seed length | the seed's byte count, 8 bytes, big-endian | Stops seed `"ab"` + one counter from ever matching seed `"a"` + another |
| Seed | the seed's UTF-8 bytes | |
| Counter | `i`, 8 bytes, big-endian | Each draw is different |

SHA-256 of those bytes gives 32 bytes, read as one 256-bit number `x`.

### Worked example: seed `"astragal"`, draw 0

```
message  61 73 74 72 61 67 61 6c 2f 73 68 61 32 35 36 2d 63 74 72 2f 31 00   "astragal/sha256-ctr/1" + 00
         00 00 00 00 00 00 00 08                                            seed length: 8
         61 73 74 72 61 67 61 6c                                            "astragal"
         00 00 00 00 00 00 00 00                                            counter: 0
SHA-256  ad1bfab250f4a95c6589560e98d05bb30cfb57310f5c30107dd4c12e4c2f1bd6
```

Draws 1 and 2 differ only in the last byte (`01`, `02`) and give completely different
hashes (`a7e7b0cd…`, `7da74db0…`). Each draw depends only on the seed and its number,
so any single die can be recomputed without the ones before it.

## From a draw to a die face

To roll a die with `n` faces, the generator needs a number from `0` to `n − 1` (the face
*index*; a d6 shows index + 1):

1. **Take the next draw** `x`.
2. **Return `x mod n`**, unless `x` is in the uneven top slice (below).

Continuing the example, `x mod 6` for draws 0, 1, 2 is `4, 3, 0`, so a d6 shows
**5, 4, 1**. Had the first die been a d20, `x mod 20 = 6` would show **7**.

**Why the uneven top slice is thrown away.** 2²⁵⁶ isn't a multiple of 6: it's 4 more
than one. If every `x` were used, faces 1 to 4 would each have one extra way to come up
than 5 and 6, a tiny bias. So draws in the top `2²⁵⁶ mod n` values are **rejected**, and
the die takes another draw instead. For a d6 that's 4 values out of 2²⁵⁶, a chance of
about 10⁻⁷⁷, so it will essentially never happen, but the rule makes every face exactly
equally likely, and it's part of the specification so other implementations agree.

**A d1 takes no draw**: there's only one possible face.

## A roll's dice and its draws

During a roll, dice take draws in the order they're rolled, and the evaluator rolls in
a fixed order: operands before their operator, left before right.

| Formula, seed `"astragal"` | Draws used | Dice |
|---|---|---|
| `3d6` | 0, 1, 2 | 5, 4, 1 |
| `4d6kh3` | 0, 1, 2, 3 | 5, 4, (1), 3: the 1 is dropped |
| `(1d4)d6` | 0 for the d4, then one per d6 | the d4 decides how many d6s follow |
| `0d6 fitd` | 0, 1 | FitD's two extra dice for a zero-dice roll |

Dice that operators roll *during* the roll (exploding dice, FitD's zero-dice rule) take
the next draws, like any other. Usually draw `i` is die `i`, but not always: a rejected
draw or a d1 shifts the numbering. That's fine, because nothing stores the link between
dice and draws (see "Verifying").

## Verifying a roll

A roll's record stores the **generator's name** (`sha256-ctr/1`) and the **seed**. To
verify it, astragal rolls the same formula again with a fresh generator for that seed and
checks the dice and results match. It doesn't need to store which draw each die used:
replaying in the same order reproduces it.

```python
from astragal import RollRecord, verify

check = verify(RollRecord.from_json(text))
check.ok  # True if the replay matched exactly
check.problems  # what differed, e.g. "result: recorded 18, replay gives 10"
check.warnings  # version differences, which don't fail a matching replay
```

Editing anything that the dice decide (a face, a drop, the result, an outcome) makes the
replay differ. So does keeping real dice but claiming a different seed for them.

The generator's name fixes the whole recipe above: the UTF-8 encoding, the byte layout,
SHA-256 and the rejection rule. If any of it ever has to change, the new recipe gets a
new name (`sha256-ctr/2`), and the old one stays in the code, so records made with it
still verify. Known-answer tests in `tests/test_rng.py` fail if the recipe changes by
accident.

## Reproducing a die by hand

Nothing above needs astragal. In plain Python:

```python
import hashlib


def draw(seed: str, counter: int) -> int:
    seed_bytes = seed.encode("utf-8")
    message = (
        b"astragal/sha256-ctr/1\x00"
        + len(seed_bytes).to_bytes(8, "big")
        + seed_bytes
        + counter.to_bytes(8, "big")
    )
    return int.from_bytes(hashlib.sha256(message).digest(), "big")


def roll(seed: str, sides: int, count: int) -> list[int]:
    faces, counter = [], 0
    limit = 2**256 - 2**256 % sides
    while len(faces) < count:
        x = draw(seed, counter)
        counter += 1
        if x < limit:
            faces.append(x % sides + 1)
    return faces


print(roll("astragal", 6, 3))  # [5, 4, 1]
```

## In tests

Tests don't need real randomness: anything with a `randbelow(n)` method can be a roller's
generator (the `Rng` protocol). `tests/fixed_rng.py` returns the faces a test asks for.
Rolls made that way have no seed, so their records can't be verified.
