# astragal — dice, faces and counters

How astragal models a die, so that it can roll a d6, a Fate die (−, 0, +) or a die with
symbols instead of numbers. The code is in [`src/astragal/dice.py`](../src/astragal/dice.py)
and [`src/astragal/values.py`](../src/astragal/values.py); the decisions behind it are in
[design.md](design.md#dice-and-results).

## In one paragraph

A **die** is a name and a list of **faces**. Rolling a die picks one face. A face isn't
just a number: it has a **label** (what it shows), an optional **value** (its number,
for "keep the highest"), and **counters** (what it adds to the result). An ordinary d6
face "4" has value 4 and adds 4 to `total`. A symbol face like "success+advantage" has
no value, and adds 1 to `genesys.success` and 1 to `genesys.advantage`. A roll's result
is the counters of its kept dice, added up.

## A face has three parts

```python
Face(label, value, counters)
```

| Face | Label | Value | Counters |
|---|---|---|---|
| d6 showing 4: `Face.number(4)` | `"4"` | `4` | `{"total": 4}` |
| Fate die showing + | `"+"` | `1` | `{"total": 1}` |
| Fate die showing − | `"-"` | `-1` | `{"total": -1}` |
| Symbol die, success | `"success"` | `None` | `{"genesys.success": 1}` |
| Symbol die, two symbols | `"success+advantage"` | `None` | `{"genesys.success": 1, "genesys.advantage": 1}` |
| Symbol die, blank | `"blank"` | `None` | `{}` |

- **Label**: how the face is shown, in the CLI and in records. Any non-empty text.
- **Value**: the face's number, or `None` if it has none. Only operators that compare
  faces use it: `kh` and `kl` (keep highest or lowest) and `>=` and `<=` (count
  successes). Using them on faces with no value is an error, because "the highest
  symbol" means nothing:

  ```
  'kh' needs numbered faces, but rolled 'success'
  ```

- **Counters**: what the face adds to the result when the die is kept. This is how one
  face can count towards several things at once, or towards nothing.

For an ordinary die, the three parts all say the same thing (label `"4"`, value 4, adds
4 to `total`), which is why they're easy to mix up. They come apart for other dice.

## A die is a name and its faces

```python
FATE = Die(
    "dF",
    (
        Face("-", -1, {"total": -1}),
        Face("0", 0, {"total": 0}),
        Face("+", 1, {"total": 1}),
    ),
)

Die.numbered(6)  # the d6 that "3d6" rolls: name "d6", faces 1 to 6
```

- A face can appear more than once. A real Fate die has six sides, two each of −, 0 and
  +; listing those six faces gives the same odds as listing the three once.
- `Die.numbered(sides)` doesn't store its faces: it makes face `n` when asked for it, so
  a d1000000 costs no memory.
- The die's **name** (`"d6"`, `"dF"`) is what records and the CLI show. A pack's own
  dice should be named after the pack, like `genesys.ability`, so dice from different
  packs never share a name.

## Rolling picks a face by its index

To roll a die with `n` faces, the generator picks an **index** from 0 to `n − 1`
([randomness.md](randomness.md#from-a-draw-to-a-die-face) explains how), and the die
shows the face at that position. So every face has **four** things that can be called
its "number":

| | d6 showing 4 | Fate die showing + |
|---|---|---|
| index (position in the face list, from 0) | `3` | `2` |
| label | `"4"` | `"+"` |
| value | `4` | `1` |
| counters | `{"total": 4}` | `{"total": 1}` |

The index is what randomness produces and what a record stores to say exactly which
face came up. It's an implementation detail for everything else.

## From dice to a result

A pool of dice becomes a result by adding up the counters of its **kept** dice. Dropped
dice add nothing.

```
4dF showing  −  +  +  0    → total = −1 + 1 + 1 + 0 = 1
3 symbol dice showing  success, success+advantage, blank
                            → genesys.success = 2, genesys.advantage = 1
```

Every counter the dice *could* produce is in the result, at 0 if no kept die added to
it. So `0d6` is total 0 rather than an empty result, and a symbol pool that rolled only
blanks still has `genesys.success = 0` to read.

Counter names follow the same rule as outcome names: core uses plain names (`total`),
and packs use names that start with the pack's name (`genesys.success`), so two packs
can't collide.

## What a record keeps

A record's [`DieRecord`](architecture.md#how-each-dies-final-state-reaches-the-record)
stores the die's **name**, the face's **index** and its **label**, and who dropped it.
It doesn't store the value or the counters:

- The **label** is for people reading the record.
- The **index** is exact even when two faces share a label (the two `+` faces of a
  six-sided Fate die), and it's what verifying a roll compares.
- The **value and counters** are already reflected in the record's result, and come
  back from the die's definition whenever the roll is repeated.

## Where dice come from today

Core's `d` makes numbered dice (`3d6`, `d20`, `(1d4)d6`). A pack makes any other die
rollable by giving it a name:

```python
fate.die("F", DF)  # now `4dF`, `dF` and `(1d4)dF` roll it
```

The shipped Fate pack (`astragal.packs.fate`) does exactly this, and
[packs.md](packs.md#a-die-of-your-own) shows how to add a die to a pack of your own.

That registers `dF` as two operators: a postfix one for `4dF`, and a *term* (an
operator with no operands) for a bare `dF`. Both roll through `ctx.roll(die, count)`,
the same way core's `d` does, so the dice count towards the dice limit and appear in
the roll's record under the die's own name (`dF` above, or something like
`genesys.ability`).

- A name is letters and `_`, starting with a letter: `F`, `A`, `ability`, `my_die`. No
  digits, so a name can never shadow an ordinary `d6`.
- Several names can roll one die, so a pack can offer `dA` for quick typing and
  `dability` for clarity.
- Two loaded packs that use the same name are a `PackConflictError` when the roller is
  built.
- A letter operator straight after a named die needs a space: `4dF kh2`. Without it,
  `dFkh` is read as one (unknown) word.

The Fate, Genesys and other packs in step 5 use this. A pack can also write its own
operator that calls `ctx.roll` directly, for dice that need special rolling rules.
