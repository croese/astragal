# astragal

<img src="https://raw.githubusercontent.com/croese/astragal/main/docs/images/header.svg" alt="astragal: dice formulas, game systems, verifiable rolls. Four dice for 4d6kh3 give 16, with the 1 dropped." width="100%">

[![PyPI](https://img.shields.io/pypi/v/astragal)](https://pypi.org/project/astragal/)
[![CI](https://img.shields.io/github/actions/workflow/status/croese/astragal/ci.yml?branch=main&label=CI)](https://github.com/croese/astragal/actions/workflows/ci.yml)
[![Python versions](https://img.shields.io/pypi/pyversions/astragal)](https://pypi.org/project/astragal/)
[![License](https://img.shields.io/pypi/l/astragal)](https://github.com/croese/astragal/blob/main/LICENSE)

A dice roller for tabletop games, as a Python library and a command. It reads dice
formulas like `4d6kh3` or `10d10!>=8`, knows how several game systems read a roll, and
can prove a roll wasn't faked.

```
$ astragal "4d6kh3" "3d6 fitd"
4d6kh3 → 16
  d6: 4 (1) 6 6
3d6 fitd → 6 (fitd.tier: critical, fitd.critical: True)
  d6: 6 (6) (3)
```

- **Game systems built in**: Powered by the Apocalypse, Forged in the Dark, Fate,
  Chronicles of Darkness, Shadowrun 5e, Genesys and The Wildsea. Each knows its own
  dice and rules: highest die, counted successes, symbols that cancel, a fallback when
  the pool is empty.
- **Repeatable, checkable rolls**: every roll can be saved as a record with its seed and
  every die. Anyone can roll it again and check that it matches, which suits
  play-by-post games and dice bots.
- **Extensible**: a game system is a *pack* of Python functions that adds dice and
  keywords to the formula language. You can write your own.

astragal is at version 0.1, an early release: see [Stability](#stability).

## Install

astragal needs Python 3.13 or newer.

```sh
pip install astragal        # or: uv add astragal
```

To use only the command, without installing anything into a project:

```sh
uvx astragal "3d6+2"        # or: pipx run astragal "3d6+2"
```

## On the command line

```
$ astragal "3d6+2" "2d20kl1"
3d6+2 → 12
  d6: 1 3 6
2d20kl1 → 11
  d20: (17) 11
```

Each roll shows its result, then every die. Dice in parentheses were rolled but don't
count, like the 17 that `kl1` (keep the lowest one) dropped. Each roll also shows its
seed, left out here.

All the shipped game systems are loaded unless `--pack` picks some. `--seed` makes rolls
repeatable, and `--json` and `--verify` save rolls and check them later. The
[command-line guide](https://github.com/croese/astragal/blob/v0.1.0/docs/cli.md) covers
everything.

## In Python

```python
from astragal import Roller
from astragal.packs import fitd

roller = Roller([fitd])
result = roller.roll("3d6 fitd")

int(result)  # e.g. 5, the die that was read
result.outcomes["fitd.tier"]  # e.g. "partial success"
```

A result holds **counters**, numbers that add up (`total`, `successes`), and
**outcomes**, names for what happened (`fitd.tier`, `sr.glitch`). `str(result)` shows
both: `5 (fitd.tier: partial success, fitd.critical: False)`.

For a record of the roll, with every die, the seed and the packs, use `roll_record`:

```python
from astragal import RollRecord, verify

record = roller.roll_record("3d6 fitd")
text = record.to_json()  # save or send it

verify(RollRecord.from_json(text)).ok  # True, unless the record was edited
```

## Formulas

| Formula | Means |
|---|---|
| `3d6`, `d20` | roll three six-sided dice and add them; one twenty-sided die |
| `3d6+2`, `2d6-1`, `2*d4`, `7/2` | arithmetic on the total; `/` rounds down |
| `4d6kh3`, `2d20kl1` | keep the highest 3, the lowest 1 (`kh` alone keeps 1) |
| `3d6!`, `10d10!8` | explode: a die showing its highest face (or 8 or more) adds another die |
| `2d6r1`, `2d6ro2` | reroll dice showing 1 (until they don't), or 2 or less (once) |
| `8d10>=8`, `4d6<=2` | count the dice showing 8 or more, or 2 or less, as successes |
| `(2d6+1d8)kh1` | `+` between dice joins them into one pool, so `kh1` keeps the best of all three |
| `(1d4)d6` | the number of dice can itself be rolled |

Operators that read dice (`kh`, `!`, `>=`, ...) go right after the dice. A letter
operator after a named die needs a space: `4dF kh2`.

## Game systems

Each pack adds keywords that read a roll the way its game does. Put the keyword at the
end of the formula.

| Pack | Example | Reads |
|---|---|---|
| `pbta` Powered by the Apocalypse | `2d6+1 pbta`, `2d6+2 pbta.adv` | the total: strong hit, weak hit or miss; `pbta.adv` adds 12+ for advanced moves |
| `fitd` Forged in the Dark | `3d6 fitd`, `2d6 fitd.resist` | the highest die, with a critical on two 6s and the zero-dice rule; `fitd.resist` gives the stress cost |
| `fate` Fate | `4dF+2 fate` | Fate dice (`dF`) and the ladder, terrible to legendary |
| `cofd` Chronicles of Darkness | `8d10 cofd`, `8d10 cofd 9`, `6d10 cofd.rote` | successes on 8+, 10-again built in (`cofd 9` for 9-again), rote actions, the chance die for `0d10` |
| `sr` Shadowrun 5e | `12d6 sr`, `12d6 sr 4` | hits on 5+, glitches and critical glitches, an optional limit |
| `genesys` Genesys | `2dA+dP+2dD genesys` | six symbol dice (`dB dA dP dS dD dC`), with successes against failures and advantages against threats cancelled |
| `wildsea` The Wildsea | `5d6 wildsea`, `5d6 wildsea 2` | the highest die, twists on doubles, cutting the highest dice (`wildsea 2`) |

```
$ astragal "2dA+dP+2dD genesys" "5d6 wildsea 2"
2dA+dP+2dD genesys → genesys.success=2, genesys.advantage=-2, genesys.triumph=0, genesys.despair=0 (genesys.succeeded: True)
  genesys.ability: success advantage  genesys.proficiency: success  genesys.difficulty: threat+threat threat
5d6 wildsea 2 → 5 (wildsea.tier: conflict, wildsea.twist: True, wildsea.fallback: False)
  d6: (5) 5 3 (6) 3
```

Mistakes are caught before any dice are rolled, and point at the problem:

```
$ astragal "(4d6>=5)+1"
error: '+' needs 'total', but its left side (from '>=') has only 'successes'
  (4d6>=5)+1
          ^
```

## Repeatable and verifiable rolls

Every roll has a **seed**, a string that decides its dice. The same seed and formula
always give the same dice, on any machine: the dice generator is pinned by name and
never changes. A
**record** keeps the formula, the seed, every die (dropped ones too), the result and
the packs used. `verify` rolls it again and checks every part matches, so an edited
result or die is caught:

```
$ astragal --verify rolls.json
ok: 3d6 fitd → 6 (fitd.tier: critical, fitd.critical: True) (seed table/0)
FAILED: 2d6+1 pbta → 12 (pbta.tier: strong hit) (seed table/1)
  result: recorded 12 (pbta.tier: strong hit), replay gives 10 (pbta.tier: strong hit)
```

Seeds are hashed with SHA-256, so dice can't be predicted without the seed.
[randomness.md](https://github.com/croese/astragal/blob/v0.1.0/docs/randomness.md)
explains how a seed becomes dice, precisely enough to check a roll by hand.

## Writing your own pack

A pack is a few Python functions registered on a `Pack`. The simplest names the result
of a roll:

```python
from astragal import Pack, Roller, range_table

lantern = Pack("lantern", version="0.1.0")
lantern.outcome(
    "lantern",
    rules={"lantern.tier": range_table({"15+": "bright", "8-14": "dim", "..7": "dark"})},
)
lantern.seal()

Roller([lantern]).roll("2d10+3 lantern")  # e.g. 13 (lantern.tier: dim)
```

Packs can also add dice with their own faces, roll extra dice, drop dice, and declare
what they need so mistakes are caught when a formula is parsed. The
[pack guide](https://github.com/croese/astragal/blob/v0.1.0/docs/packs.md) builds one
step by step.

## Stability

astragal is at 0.x. Until 1.0, a minor version (0.2, 0.3, ...) may change the Python
API or the command's options, and the
[changelog](https://github.com/croese/astragal/blob/v0.1.0/CHANGELOG.md) says what
changed and how to update.

What's public: the names exported from `astragal`, the shipped packs in
`astragal.packs`, the record format (`astragal-record/1`) and the dice generator
(`sha256-ctr/1`). Other modules are internal. The command's text output is for people
and may change; programs should read `--json` records.

Records stay verifiable across versions: the generator is pinned by name, so a record
made with 0.1 should verify with any later version.

## Documentation

- [Command-line guide](https://github.com/croese/astragal/blob/v0.1.0/docs/cli.md)
- [Writing a pack](https://github.com/croese/astragal/blob/v0.1.0/docs/packs.md)
- [Dice, faces and counters](https://github.com/croese/astragal/blob/v0.1.0/docs/dice.md)
- [Randomness, seeds and verifying](https://github.com/croese/astragal/blob/v0.1.0/docs/randomness.md)
- [Architecture](https://github.com/croese/astragal/blob/v0.1.0/docs/architecture.md) and
  [design decisions](https://github.com/croese/astragal/blob/v0.1.0/docs/design.md)
- [Changelog](https://github.com/croese/astragal/blob/v0.1.0/CHANGELOG.md)

## Development

```sh
uv sync
uv run pytest
uv run ruff check .
uv run ruff format .
uv run mypy
```

Releases are described in
[RELEASING.md](https://github.com/croese/astragal/blob/main/RELEASING.md).

## License

MIT. Game names belong to their publishers; astragal implements their dice rules and
isn't affiliated with them.
