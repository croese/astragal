# astragal — the command line

How to roll dice, pick game systems, and save and check rolls with the `astragal`
command. The formula language is summarised in the
[README](../README.md#formulas); `astragal --help` lists the options and the shipped
packs.

## Install

```sh
pip install astragal          # installs the `astragal` command
uvx astragal "3d6+2"          # or run it without installing
```

`python -m astragal` runs the same command, for example from a source checkout.

## Rolling

Give one or more formulas. Quote each one, since shells treat characters like `!`, `>`
and `(` specially:

```
$ astragal "3d6+2" "4d6kh3"
3d6+2 → 12
  d6: 1 3 6
  seed: 9c1f6e0a...
4d6kh3 → 16
  d6: 4 (1) 6 6
  seed: 27d40b3c...
```

Each roll shows:

1. **The formula and its result.** A plain number is the total. Other counters show
   with their names (`successes=2`), and outcomes in parentheses
   (`(fitd.tier: critical, fitd.critical: True)`).
2. **Every die rolled**, grouped by kind of die, in the order they were rolled. A die in
   parentheses was rolled but doesn't count: dropped by `kh` or `kl`, rerolled by `r`,
   or not read by a game system's keyword. Dice added by exploding (`!`) or rerolling
   appear after the dice they came from.
3. **The seed**, which decides the dice. Rolling the same formula with the same seed
   gives the same dice.

A formula that can't be rolled prints an error and the rest still roll. Mistakes in a
formula are found before any dice are rolled, with a caret under the problem:

```
$ astragal "4d6kj3" "(4d6>=5)+1" "2d0"
error: unknown operator 'kj', did you mean 'kl' or 'kh'?
  4d6kj3
     ^
error: '+' needs 'total', but its left side (from '>=') has only 'successes'
  (4d6>=5)+1
          ^
error: 2d0: a die needs at least 1 side, got d0
```

## Game systems

Every shipped pack is loaded by default, so any game's keywords work straight away:

```
$ astragal "2d6+1 pbta" "8d10 cofd" "5d6 wildsea 2"
2d6+1 pbta → 5 (pbta.tier: miss)
  d6: 1 3
8d10 cofd → successes=2 (cofd.tier: success, cofd.chance: False)
  d10: 1 9 1 1 7 9 3 4
5d6 wildsea 2 → 5 (wildsea.tier: conflict, wildsea.twist: True, wildsea.fallback: False)
  d6: (5) 5 3 (6) 3
```

(Seed lines are left out of the examples from here on.)

`astragal --help` ends with each pack and the keywords and dice it adds. The
[README](../README.md#game-systems) says what each one reads.

**`--pack NAME`** loads only the packs you name, and can be repeated. Core (the
dice, arithmetic, `kh`, `!`, `>=` and so on) is always loaded:

```sh
astragal --pack fitd --pack pbta "3d6 fitd"
```

A keyword from a pack that isn't loaded gets a hint: "unknown operator 'fitd', which is
in the 'fitd' pack (not loaded)".

**Your own pack** loads as `module:attribute`, where `module` is a Python file or module
and `attribute` the `Pack` in it. The current folder is searched first, so a
`lantern.py` next to you works:

```sh
astragal --pack lantern:lantern "2d10+3 lantern"
```

Naming `--pack` replaces the default, so add any shipped packs you want too. The
[pack guide](packs.md) shows how to write one.

## Repeatable rolls: `--seed`

`--seed TEXT` makes the rolls repeatable. Each formula gets its own seed, `TEXT/0`,
`TEXT/1` and so on, in order:

```
$ astragal --seed demo "3d6+2" "4d6kh3"
3d6+2 → 12
  d6: 1 3 6
  seed: demo/0
4d6kh3 → 16
  d6: 4 (1) 6 6
  seed: demo/1
```

Running the same command again gives the same dice. Without `--seed`, each roll gets a
fresh random seed, which the output still shows: a roll can always be repeated from it.

A seed decides the dice, so anyone who knows it in advance knows the roll. For rolls
that must be fair, let astragal pick the seed.

## Saving rolls: `--json`

`--json` prints each roll as a full record, one JSON object per line ([JSON
Lines](https://jsonlines.org/)), instead of the text above:

```
$ astragal --seed table --json "3d6 fitd" "2d6+1 pbta" > rolls.json
```

A record holds the formula, the result (counters and outcomes), every die with its face
and why it was dropped, the seed, the dice generator, and the versions of astragal and
of each pack the formula used. Its format is named in the record (`astragal-record/1`)
and is the stable way for programs to read rolls; the text output may change between
versions. Errors still go to standard error, so the file holds only records.

## Checking rolls: `--verify`

`--verify FILE` rolls each saved record again, with its seed and packs, and checks that
everything matches: the result, every die, and the packs used.

```
$ astragal --verify rolls.json
ok: 3d6 fitd → 6 (fitd.tier: critical, fitd.critical: True) (seed table/0)
ok: 2d6+1 pbta → 10 (pbta.tier: strong hit) (seed table/1)
```

A record that was edited after it was rolled fails, and says what differs:

```
$ astragal --verify rolls.json
ok: 3d6 fitd → 6 (fitd.tier: critical, fitd.critical: True) (seed table/0)
FAILED: 2d6+1 pbta → 12 (pbta.tier: strong hit) (seed table/1)
  result: recorded 12 (pbta.tier: strong hit), replay gives 10 (pbta.tier: strong hit)
```

- `FILE` can be `-` to read standard input: `cat rolls.json | astragal --verify -`. The
  file can hold one record or many, one per line.
- Shipped packs load by name from each record. A record made with your own pack needs
  it: `astragal --verify rolls.json --pack lantern:lantern`.
- A record made with a different version of astragal or a pack still verifies if its
  dice match, with a warning naming the versions.
- A record whose seed was chosen in advance proves only that the dice follow from that
  seed. Records are most useful when the roller picks the seed, or publishes it after
  the roll.

`--verify` is its own mode: it can't be combined with formulas, `--seed` or `--json`.

## Exit status

| Status | Means |
|---|---|
| 0 | every formula rolled, or every record verified |
| 1 | a formula couldn't be rolled, or a record didn't match |
| 2 | a usage error: a bad option, an unknown pack, no formulas |

## For scripts

- Read `--json` records, not the text output: the text is for people and may change.
- Each record is complete on one line, so tools like `jq` work on the output:
  `astragal --json "3d6" | jq .result.counters.total`.
- `astragal --version` prints the version, which records also store.
