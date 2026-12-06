# astragal — writing a pack

How to add a game system to astragal: its dice, its keywords, and how it reads a roll.
This guide builds one small pack step by step, for a made-up game called Lantern. Every
step has a shipped pack that does the same thing for a real game, listed at the end;
read those next.

You'll want to know a little about how a roll works first. [dice.md](dice.md) covers
dice, faces and counters. [architecture.md](architecture.md) covers what happens when a
formula is rolled. The reasons behind the design are in [design.md](design.md).

## In one paragraph

A **pack** is a named set of operators: the words and symbols a formula can use, like
`kh`, `fitd` or `dF`. Each operator is a plain Python function that gets the roll so
far and returns a new value. You make a `Pack`, register functions on it with
decorators, and load it into a `Roller`. People then type your keywords in formulas:
`2d10+3 lantern`. Packs never change the parser or the evaluator; core's own `+` and `d`
are written exactly the same way.

## The smallest pack: a keyword that names the result

Lantern rolls 2d10 plus a skill: 15 or more is "bright", 8 to 14 "dim", 7 or less
"dark". A keyword that reads the total and names it is one call:

```python
from astragal import Pack
from astragal.rules import range_table

lantern = Pack("lantern", version="0.1.0")

TIERS = range_table({"15+": "bright", "8-14": "dim", "..7": "dark"})
lantern.outcome("lantern", rules={"lantern.tier": TIERS})

lantern.seal()
```

```python
>>> Roller([lantern], seed="demo").roll("2d10+3 lantern")
7 (lantern.tier: dark)
```

The result keeps its counters (the total, 7) and gains an **outcome**, `lantern.tier`.
Counters are numbers that add up; outcomes are names for what happened (a string, a
bool or an int), and are never added. That split is why `(2d10 lantern) + 1` is refused:
adding would throw the outcome away. Outcome keywords go at the end of a formula.

What each part does:

- **`Pack("lantern", version=...)`**: the name must be a Python identifier, and it
  namespaces everything the pack adds. The version is written into roll records, so
  [verify](#records-and-verify) can say when a record was made with an older pack.
- **`range_table`**: ranges like `"15+"`, `"8-14"`, `"..7"`, `"6"` and negative ones
  like `"-2..0"`. Overlapping ranges are an error when the table is built.
- **`lantern.outcome(keyword, rules=...)`**: registers `lantern` as a keyword that runs
  each rule and stores its answer under that name. Outcome names must start with the
  pack's name: `lantern.tier`, not `tier`.
- **`seal()`**: no more operators can be added. Seal a pack at the end of its module, so
  code that imports it can't change it for everyone else.

## Loading and trying a pack

In Python, pass it to a roller. Core is always loaded too:

```python
from astragal import Roller

roller = Roller([lantern])  # Roller([lantern, other_pack]) for several
roller.roll("2d10+3 lantern")
roller.roll_record("2d10+3 lantern")  # the result, every die, the seed and the packs
```

From the command line, name it as `module:attribute`, run from the folder that has
`lantern.py` (or anywhere it can be imported from):

```
$ python -m astragal --pack lantern:lantern --seed demo "2d10+3 lantern"
2d10+3 lantern → 7 (lantern.tier: dark)
  d10: 3 1
  seed: demo/0
```

Two loaded packs can't define the same operator: the roller refuses with
`PackConflictError` when it's built: "operator 'x' is defined twice: as postfix in pack
'a' and as postfix in pack 'b'".

## Rules: reading a roll

A rule is any callable that takes a `RuleInput` and returns an outcome value, or `None`
for "doesn't apply". A `RuleInput` is the roll's `Result` (its counters and the outcomes
set so far) plus the dice behind it:

| You want | Write |
|---|---|
| a counter | `roll["total"]`, `roll["lantern.flames"]`; `int(roll)` for the total |
| an outcome set by an earlier rule | `roll.outcomes["lantern.tier"]` |
| the dice that count | `roll.kept`: each has `.face.label`, `.face.value` and `.index` |
| every die, dropped ones too | `roll.dice` |

Lantern gives a *spark* when the two dice match:

```python
from astragal.rules import RuleInput, reads


@reads()  # reads only the dice, no counters: see below
def spark(roll: RuleInput) -> bool | None:
    if not roll.kept:
        return None  # no dice to look at (see below): leave the outcome unset
    values = [rolled.face.value for rolled in roll.kept]
    return len(values) != len(set(values))


lantern.outcome(
    "lantern",
    rules={"lantern.tier": TIERS, "lantern.spark": spark},
    optional={"lantern.spark"},
)
```

Rules run in order, and each sees the outcomes set before it. A rule returning `None`
is an error, unless its name is in `optional`: then that outcome is just left unset.

**Rules only see dice when the keyword is applied to dice.** In `2d10 lantern` the rule
gets the pool; in `2d10+3 lantern` the `+3` has already turned it into a plain total, so
`roll.kept` is empty. That's why `spark` returns `None` instead of `False` there: it
can't tell. If your system reads the dice *and* adds a bonus, write an operator (below)
that takes the bonus as its number: `2d10 lantern 3`.

`first_match(rule, rule, ...)` tries rules in order and takes the first answer that
isn't `None`, so a special case can sit in front of a table:
`first_match(crit, TIERS)`.

### Declaring what a rule reads

The keyword is [checked when the formula is parsed](#contracts-mistakes-caught-before-rolling)
if every rule says which counters it reads. `range_table` and `first_match` declare
theirs; a function declares with `@reads(...)`, naming the counters (or earlier
outcomes) it reads:

```python
@reads("total", "lantern.flames")
def blaze(roll: RuleInput) -> bool:
    return roll["total"] >= 15 and roll["lantern.flames"] > 0
```

`@reads()` with no names, as on `spark`, is a rule that reads only the dice. With every
rule declared, `3dW lantern` fails when parsing ("'lantern' needs 'total'"), because the
wick dice have no total. A keyword with an undeclared rule is checked only when rolled,
where a formula it can't read is a `RollError` ("'lantern' can't read this roll: ...").

## A die of your own

Lantern also has a *wick die*: a d6 with three flames, one smoke and two blanks. A die is
a name and a list of faces; each face has a label (what it shows), a value (its number,
or `None` for symbols) and counters (what it adds to the result when kept):

```python
from astragal import Die, Face

FLAME = Face("flame", None, {"lantern.flames": 1})
SMOKE = Face("smoke", None, {"lantern.smoke": 1})
BLANK = Face("blank", None, {})
WICK = Die("lantern.wick", (BLANK, BLANK, SMOKE, FLAME, FLAME, FLAME))

lantern.die("W", WICK)
```

`lantern.die("W", WICK)` makes the die rollable as `dW`, like an ordinary die: `3dW`, a
bare `dW`, `(1d4)dW`. A pool of them adds up its counters: `3dW` showing flame, smoke,
flame gives `lantern.flames=2, lantern.smoke=1`. Pools of different dice join with `+`
(`2dW+1d6`), and every die appears in the record under the die's own name
(`lantern.wick`). [dice.md](dice.md) explains faces, values and counters in full.

Things to know:

- **Names** are letters and `_`, starting with a letter: `W`, `wick`, `F`. No digits,
  since `4dW2` would be ambiguous. Several names can roll the same die.
- **Repeated faces** are fine: the record tells the two blanks apart by their index.
  Give each face the real odds: a die with two blanks lists the blank twice.
- **Symbol faces** (value `None`) can't be used with `kh`, `kl`, `>=` or a numbered `!`,
  which compare values. A die whose faces have values (Fate's −1, 0, +1) works with all
  of them.
- **A space is needed** before a word after a named die: `4dW kh2`, not `4dWkh2`, which
  reads as one unknown word. `4d6kh2` is fine because of the 6.

## An operator: when a table isn't enough

Write a full operator when the keyword has to **roll dice**, **drop dice**, read them
in a way counters can't express, or **take a number**. Lantern's `lantern.gutter` keyword
makes each smoke snuff out one flame, and says whether the lantern stays lit:

```python
from astragal import Keeps, Precedence, Result, RollError
from astragal.context import RollContext
from astragal.values import Pool, Value


@lantern.postfix(
    "lantern.gutter",
    precedence=Precedence.OUTCOME,
    requires={"lantern.flames", "lantern.smoke"},
    provides={"lantern.flames"},
    outcomes={"lantern.lit"},
    keeps=Keeps.NOTHING,
    requires_pool=True,
)
def gutter(ctx: RollContext, operand: Value, arg: int | None) -> Value:
    if not isinstance(operand, Pool):
        raise RollError("'lantern.gutter' needs wick dice, like '3dW lantern.gutter'")
    smoke = [i for i, d in enumerate(operand.dice) if d.kept and d.face is SMOKE]
    flames = [i for i, d in enumerate(operand.dice) if d.kept and d.face is FLAME]
    snuffed = set(flames[: len(smoke)])
    dice = tuple(
        d.drop("lantern.gutter") if i in snuffed else d for i, d in enumerate(operand.dice)
    )
    ctx.observe(Pool(dice, operand.rolled_from))  # we return a Result: record the drops
    left = len(flames) - len(snuffed)
    return Result({"lantern.flames": left}).with_outcomes({"lantern.lit": left > 0})
```

```
$ python -m astragal --pack lantern:lantern --seed c "3dW lantern.gutter"
3dW lantern.gutter → lantern.flames=1 (lantern.lit: True)
  lantern.wick: (flame) smoke flame
  seed: c/0
```

The smoke snuffed the first flame, which shows as dropped.

### The four kinds of operator

| Decorator | Where it sits | Function gets | Example |
|---|---|---|---|
| `@pack.prefix(symbol, precedence=...)` | before its operand | `(ctx, operand)` | `-x`, `adv d20` |
| `@pack.infix(symbol, precedence=...)` | between two operands | `(ctx, left, right)` | `+`, `vs` |
| `@pack.postfix(symbol, precedence=..., arg=...)` | after its operand | `(ctx, operand, arg)` | `kh3`, `fitd` |
| `@pack.term(symbol)` | alone, no operands | `(ctx)` | a bare `dF` |

Each decorator returns your function unchanged, so you can call it directly in tests.
Most packs need only postfix keywords; `pack.die` registers its own postfix and term.

Symbols may use letters, punctuation, `.` and `_`, but no digits, spaces or
parentheses. A keyword beyond the pack's own name is dotted with it: `fitd.resist`,
`pbta.adv`, `lantern.gutter`. A symbol that ends in a letter only matches a whole word,
so `lantern` never matches the start of `lantern.gutter`, and a typo gets a hint:
"unknown operator 'lantern.guter', did you mean 'lantern.gutter' or 'lantern'?".

**`arg`** is for a number written right after a postfix symbol (`kh3`, `wildsea 2`):
`Arg.NONE` (the default), `Arg.OPTIONAL` (the function gets `None` without one) or
`Arg.REQUIRED`.

### Precedence

Precedence says how tightly an operator holds its operands; higher binds tighter. Use
the named levels, or a number between them (`Precedence.SUM - 5`):

| Level | Value | Used by |
|---|---|---|
| `OUTCOME` | 10 | keywords that read the whole roll: `2d10+3 lantern` is `(2d10+3) lantern` |
| `SUM` | 20 | `+`, `-` |
| `PRODUCT` | 30 | `*`, `/` |
| `PREFIX` | 40 | `-x`, `adv` |
| `MODIFIER` | 50 | `kh`, `!`, `r`, `>=`: they apply to the dice term, `4d6kh3+1` is `(4d6kh3)+1` |
| `DICE` | 60 | `d`, named dice |

### Values: Pool and Result

An operator gets and returns **values**. A `Pool` is dice that are still dice: each one
a `RolledDie` with `.face`, `.index`, `.die` and `.kept`. A `Result` is counters, maybe
with outcomes. `as_result(value)` turns either into counters, adding up the kept dice.

- Return a **Pool** when the dice should stay dice for the next operator: that's what
  `kh` does, so `4d6kh3 fitd` reads the three kept dice.
- Return a **Result** when you've read the dice: totals, successes, outcomes.
- Pools are immutable. `rolled.drop("lantern.gutter")` returns a dropped copy of a die, and
  `dataclasses.replace(pool, dice=...)` a copy of the pool.
- Read only **kept** dice (`pool.kept`, or check `rolled.kept`), so your keyword works
  after `kh` and `kl`. Decide what an empty pool means: FitD and CofD have rules for
  zero dice; the Wildsea rolls a fallback die.
- `result.with_outcomes({...})` adds outcomes; setting one that's already set is an
  error. Raise `RollError` with a short message for a formula your operator can't roll.

### The roll context

`ctx` is the roll in progress. Two methods matter:

- **`ctx.roll(die, count)`** rolls dice and returns a `Pool`. **Always roll through
  it**, never with `random`: that's what makes a roll repeatable from its seed, counts
  the dice towards the roller's limit, and puts them in the record.
- **`ctx.observe(pool)`** records the latest state of some dice. The evaluator observes
  every value an operator returns, so an operator that returns a pool doesn't need it.
  An operator that drops dice and then returns a **Result** does, or the record won't
  show the drops; `lantern.gutter` above, FitD and the Wildsea all do this.

Core's operators are plain functions too, and you can call them: CofD's keyword calls
`astragal.packs.core.explode(ctx, pool, again)` for its 10-again rather than repeating
it.

[architecture.md](architecture.md#the-roll-context) explains the context, and how each
die's final state reaches the record.

## Contracts: mistakes caught before rolling

The keyword arguments after `precedence` in `lantern.gutter` are its **contract**. They're
optional, and checked when a formula is parsed, before any dice are rolled. A formula
that doesn't fit is a `FormulaCheckError` pointing at the operator:

```
$ python -m astragal --pack lantern:lantern "2d10 lantern.gutter"
error: 'lantern.gutter' needs 'lantern.flames' and 'lantern.smoke', but its operand (from 'd') has only 'total'
  2d10 lantern.gutter
       ^
```

| Key | Says | Example |
|---|---|---|
| `requires` | names each operand must have | `{"total"}`: `d` needs numbers on both sides |
| `requires_pool` | the operand must be dice; for an infix operator, its left side | `True` for `kh`, `>=`, `fitd`, `lantern.gutter` |
| `provides` | counters the result has | `{"successes"}` for `>=` |
| `outcomes` | outcome names the result has | `{"lantern.lit"}` |
| `keeps` | what passes through from the operands: `Keeps.NOTHING` (only what you provide), `Keeps.COUNTERS` (counters merge in, as for `+`) or `Keeps.ALL` (outcomes too, as for `kh`) | `Keeps.NOTHING` |
| `pooled` | whether the result is still dice: `Pooled.NO` (the default), `Pooled.YES` (`d`, `kh`) or `Pooled.JOIN` (only `+`) | `Pooled.YES` for an operator that returns a pool |

**Declare `pooled=Pooled.YES` if your operator returns a pool.** The checker takes an
operator that declares a result but not `pooled` to return counters, so a `kh` after it
would be refused: "'kh' needs dice, but its operand (from 'x') isn't dice any more".

An operator that declares no result (no `provides`, `outcomes`, `keeps` or `pooled`) is
*unknown* to the checker, and checks that depend on it are skipped: the checker only
reports what it knows is wrong. `requires` must name counters every valid operand has.
If no single name fits (a Genesys pool of only positive dice has no failure counter),
leave it out and check when rolling instead.

`pack.outcome` and `pack.die` write their contracts for you. A contract can be reused
across operators as a `Contract(...)`, which is a typed dict: `**CONTRACT`.

## Names

| What | Rule | Examples |
|---|---|---|
| pack | a Python identifier | `lantern`, `fitd` |
| outcome | starts with the pack's name and a dot (enforced) | `lantern.tier`, `sr.glitch` |
| counter | core's shared names, or the pack's name and a dot | `total`, `successes`, `lantern.flames` |
| keyword | the pack's name, or dotted with it | `lantern`, `lantern.gutter` |
| die name in a record | anything readable, usually dotted | `lantern.wick`, `genesys.ability` |

Use a core counter when it means the same thing: `total` for a number, `successes` for
counted successes (core's `>=`, CofD and Shadowrun all use it), so code can read any
pack's successes the same way. Anything particular to your game gets your prefix.

## Records and verify

A roll record lists the packs the formula used, with their versions. `verify` repeats the
roll with exactly those packs; it loads shipped packs by name, and yours from `packs=`:

```python
record = Roller([lantern]).roll_record("3dW lantern.gutter")
verify(record, packs=[lantern]).ok  # True
```

```
$ python -m astragal --pack lantern:lantern --json "3dW lantern.gutter" > rolls.json
$ python -m astragal --pack lantern:lantern --verify rolls.json
```

For records to stay verifiable:

- Roll every die through `ctx.roll`, and make everything else deterministic: the same
  dice must always give the same result.
- **Bump `version`** when a change could make an old record roll differently: a new face
  order, a different rule. `verify` warns when the versions differ, so a mismatch has an
  explanation.

## Testing a pack

Tests need particular dice. A roller takes any object with `randbelow(n)` as its random
source, so a fixed list of face indexes is enough:

```python
class FixedRng:
    """Returns these face indexes in order: 0 is a die's first face."""

    def __init__(self, *indexes: int) -> None:
        self._indexes = list(indexes)

    def randbelow(self, n: int) -> int:
        return self._indexes.pop(0)


def test_gutter() -> None:
    roller = Roller([lantern], rng=FixedRng(3, 2, 5))  # flame, smoke, flame
    assert roller.roll("3dW lantern.gutter") == {"lantern.flames": 1}


def test_records_verify() -> None:
    # Rolls made with a fixed rng have no seed, so they can't be verified: use a seed.
    record = Roller([lantern]).roll_record("3dW lantern.gutter", seed="test")
    assert verify(record, packs=[lantern]).ok
```

Worth testing for every keyword: each tier or outcome; a pool after `kh` and `kl` (only
kept dice count); the empty pool; dice of the wrong kind; arithmetic after the keyword
(`3dW lantern.gutter + 1` should fail when parsing); and that a seeded record verifies. The
shipped packs' tests in [`tests/`](../tests) do all of these, and
[`tests/test_example_pack.py`](../tests/test_example_pack.py) has one operator of each
kind.

## Checklist

- [ ] `Pack("name", version=...)`, sealed at the end of the module
- [ ] Outcome names start with `name.`; counters are core names or start with `name.`
- [ ] Every die rolled through `ctx.roll`; dice dropped before returning a Result are
      observed
- [ ] Only kept dice are read; the empty pool has a rule or a clear error
- [ ] Contracts declared, so mistakes are caught when parsing
- [ ] Errors are `RollError`s that say what to type instead (`'lantern.gutter' needs
      wick dice, like '3dW lantern.gutter'`)
- [ ] Tests with a fixed rng, plus a seeded record that verifies

## The shipped packs, by pattern

| Pattern | Pack | File |
|---|---|---|
| A keyword with one range table | PbtA (`pbta`, `pbta.adv`) | [pbta.py](../src/astragal/packs/pbta.py) |
| A die plus a keyword | Fate (`dF`, `fate`) | [fate.py](../src/astragal/packs/fate.py) |
| Read the highest die, roll extra dice, observe drops | FitD (`fitd`, `fitd.resist`) | [fitd.py](../src/astragal/packs/fitd.py) |
| Count successes, take a number, reuse core's `explode` | CofD (`cofd`, `cofd.rote`) | [cofd.py](../src/astragal/packs/cofd.py) |
| Count successes with an optional limit | Shadowrun 5e (`sr`) | [sr.py](../src/astragal/packs/sr.py) |
| Symbol dice, cancelling counters | Genesys (`dA`…`dC`, `genesys`) | [genesys.py](../src/astragal/packs/genesys.py) |
| Drop dice by a number, a fallback roll | The Wildsea (`wildsea`) | [wildsea.py](../src/astragal/packs/wildsea.py) |
| One operator of each kind | the `demo` test pack | [test_example_pack.py](../tests/test_example_pack.py) |
