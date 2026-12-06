# Changelog

What changed in each release of astragal. Until 1.0, a minor version (0.2, 0.3, ...)
may change the Python API or the command's options; each entry says what to update.

## 0.1.0 (2026-12-06)

The first release meant for use.

### Rolling

- A formula language: dice (`3d6`, `d20`, `(1d4)d6`), arithmetic (`+ - * /`), keeping
  (`kh`, `kl`), exploding (`!`, `!8`), rerolling (`r1`, `ro2`), counting successes
  (`>=`, `<=`), and joining pools of different dice with `+` (`(2d6+1d8)kh1`).
- Mistakes are found when a formula is parsed, before any dice are rolled, with a caret
  under the problem and "did you mean" hints, including for packs that aren't loaded.
- Dice can have any faces: numbers, Fate's `-`/`0`/`+`, or symbols that add named
  counters.

### Game systems

Seven packs, each adding keywords (and some, dice) that read a roll the way the game
does:

- `pbta`: Powered by the Apocalypse (`pbta`, `pbta.adv` for advanced moves).
- `fitd`: Forged in the Dark actions (`fitd`) and resistance rolls (`fitd.resist`).
- `fate`: Fate dice (`dF`) and the ladder.
- `cofd`: Chronicles of Darkness, with 10-, 9- and 8-again, rote actions (`cofd.rote`)
  and chance dice.
- `sr`: Shadowrun 5e hits, glitches and limits.
- `genesys`: Genesys's six symbol dice, with cancelling.
- `wildsea`: The Wildsea, with twists, cuts and the empty-pool rule.

### Records

- Every roll can be saved as a record (format `astragal-record/1`): formula, seed, every
  die, result and the versions of astragal and the packs used.
- `verify` rolls a record again and reports anything that differs.
- Dice come from a pinned generator (`sha256-ctr/1`), so a seed gives the same dice on
  any machine.

### The `astragal` command

- Rolls formulas, with `--seed`, `--pack`, `--json` to save records and `--verify` to
  check them. `python -m astragal` runs the same command.

### Writing packs

- `Pack` with `prefix`, `infix`, `postfix` and `term` operators, `outcome` keywords
  built from rules (`range_table`, `first_match`, `@reads`), and `die` for dice with
  their own faces.
- Contracts (`requires`, `requires_pool`, `provides`, `outcomes`, `keeps`, `pooled`)
  let a pack's mistakes be caught when a formula is parsed.
- A [guide](docs/packs.md) builds a pack step by step.
