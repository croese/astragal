# astragal — design

astragal is a Python library for dice rolling with formula parsing (named after *astragali*, the knucklebones used as ancient dice). The PyPI distribution name and import package are both `astragal`; `astragal` was available on PyPI as of 2026-12-05. This document records the design decisions made so far.

## Goals

1. **Game-system mechanics** that general dice parsers handle poorly: Forged in the Dark (FitD), Powered by the Apocalypse (PbtA), World of Darkness / Shadowrun success pools, Fate, and Genesys/FFG narrative dice.
2. **An extensible notation grammar**: plugins can add new syntax/operators.
3. **Reproducible, seeded rolls with an audit trail** (for play-by-post games, verifiable rolls).

Non-goal for now: exact probability distributions / analysis.

Existing libraries for reference: `d20` (most complete general parser), `dice`, `icepool` and `dyce` (probability).

## Core idea: a processing pipeline

```
formula string
  → parse       grammar + operator plugins → expression tree
  → roll        seeded RNG draws faces; operators reroll/explode/keep/drop → dice pool
  → aggregate   sum, highest, count successes, tally symbols → result (named counters)
  → interpret   range tables / pool-aware rules → outcome (tiers, crits, glitches)
  → record      formula, seed, every die, result, outcome, versions → roll record
```

- Rolling isn't strictly linear: reroll/explode operators request more dice from the RNG while the tree is walked.
- Recording wraps every stage, so it captures dropped and rerolled dice as well as the final value.
- Game packs aren't a stage of their own. A pack bundles hooks into several stages (syntax, face sets, aggregation rules, interpret rules).

## End users send strings; plugins are code

- Plugin authors write Python that registers syntax and behaviour.
- End users only ever send a string, e.g. `roller.roll("3d6 fitd")`. Strings are parsed, never executed as code, so they're safe to take from untrusted users.
- The active syntax depends on which packs are loaded into a `Roller`. Each roller builds its parser from its own registries.
- Detect syntax conflicts between packs when a roller is built, not when someone rolls.
- Parse errors should name the pack where possible ("unknown operator `gl`, did you mean `glitch` from the shadowrun pack, which isn't loaded?").
- Parser approach: a **Pratt parser**, where each operator declares its kind (prefix/infix/postfix) and precedence. It suits syntax added at runtime better than grammar-file tools like Lark.

## Dice and results

- Dice are a **list of faces, where a face can be any value**, not just integer sides (needed for Fate's −1/0/+1 and Genesys symbol dice).
- Results are **named counters** (name → int) rather than a single number:
  - `3d6+2` → `{"total": 13}`
  - `8d10>=8` → `{"successes": 3, "ones": 1}`
  - Genesys → `{"success": 1, "advantage": 2, "triumph": 0, "despair": 1}`
- Each face contributes to one or more counters, and aggregation adds them up (like `collections.Counter`).
- Cancellation (Genesys success/failure, WoD 1s cancelling successes) is an aggregation rule applied after summing.
- **Plain integer results must stay the easy case**: `1d20+5` should give something that acts like an int, without unpacking a dict.
  - A result is a read-only mapping of counters. When it has a `total`, it also supports `int(r)`, comparisons (`r >= 15`, `r == 13`), formatting and use as an index. It deliberately has no arithmetic: `r + 1` is a `TypeError` (write `int(r) + 1`), so a result is never silently turned into a bare int that has lost its other counters and its record. `int()` on a result without a `total` raises a clear error.
- Success counting (`8d10>=8` → `{"successes": 3}`) is in the core pack. System-specific extras (WoD ones, exploding 10s, glitches) belong in packs.
- Counters are summable integers. Interpret outputs (flags like glitch, outcome labels) are stored separately so they're never summed by mistake.

## Plugins communicate through declared named values

- Plugins talk to each other **only through named, declared values on the result**. One plugin writes `sr.ones` and another reads it, with neither importing the other.
- Names are **namespaced by pack** (`wod.successes`, `sr.hits`), plus a small set of core names (`total`, `successes`).
- Plugins declare `requires` / `provides`, so the pipeline can order them and fail when the formula is parsed (not mid-roll) if something is missing.
- Unknown or missing counter names raise errors (at least in strict mode) instead of silently returning 0.
- Records note which plugin wrote each value, for the audit trail.

## Interpret stage: callables are the single contract

- Every interpret rule is a callable `(roll) -> outcome or None`, where the roll is a `RuleInput` (a `Result` plus the dice behind it) and `None` means "doesn't apply".
- `range_table({...})` is just a helper that builds such a callable. It knows which counter it reads, so it declares its own `requires`:
  ```python
  pbta = range_table({"10+": "strong", "7-9": "weak", "..6": "miss"})  # reads `total`
  ```
  Overlapping ranges are an error when the table is built; gaps are allowed and match nothing.
- Rules that look at the whole pool (FitD crit = two or more 6s, Shadowrun glitch = ones > half the pool) are plain Python callables too.
- Composition is just functions: `first_match(crit_rule, range_table(...))`.
- In formula strings, a pack's outcome syntax (`3d6 fitd`) is a postfix operator with the lowest precedence (`Precedence.OUTCOME`). The parser gives it no special meaning; the pack registers what it does at roll time. Outcomes are attached by operators, not by a separate stage after evaluation, because some systems need to roll or aggregate differently as part of reading the dice (FitD: highest die; with zero dice, 2d6 keep lowest and no crit).
- **Outcome values are named values** in `result.outcomes`, separate from counters: namespaced name → `str | bool | int` (`{"pbta.tier": "weak hit"}`, `{"sr.glitch": True}`). They are never summed. Counters pass through an outcome operator, so `2d6+1 pbta` still has `total` 9.
- Rules receive the counters **and** the dice (for pool-aware rules). `pack.outcome("pbta", rules={"pbta.tier": range_table(...)})` wraps named rules into a postfix outcome operator. The rules run in order and each sees the outcomes set before it; the names are what the keyword provides, and must start with the pack's name. A rule returning `None` is a `RollError` unless its name is listed in `optional=`, so a declared outcome is always there. Systems that need more (FitD) write a normal `@pack.postfix` operator that returns outcomes, calling `ctx.observe` on any pool whose drops it wants recorded.
- `requires` / `provides` declarations are **optional** on operators: `requires` (names each operand must have), `provides` (counters of the result), `outcomes` (outcome names of the result) and `keeps` (what passes through from operands: nothing, counters, or all). They can be given directly on `@prefix`/`@infix`/`@postfix` or as a reusable `Contract`. Formula positions are kept on tree nodes so these errors point at the operator; core and outcome operators declare theirs, and undeclared operators are unchecked. Misuse is rejected when the formula is parsed: `(4d6>=5)+1` because `+` requires `total`, and `3d6 fitd + 2` because an operand carrying outcomes can only feed an operator that declares it keeps them (`+` would discard them). There is no special "must be outermost" grammar rule.

## Decorators and registries

- Plugins are registered with decorators that attach metadata (`requires`/`provides`), register on a **scoped registry / pack object** and return the function unchanged (so it stays directly testable):
  ```python
  @shadowrun.interpreter(requires={"sr.hits", "sr.ones"}, provides={"sr.glitch"})
  def glitch(result):
      return result["sr.ones"] > result.pool_size / 2
  ```
- **No global registries.** Registries are scoped to packs/rollers so tests don't leak and packs can coexist.
- **Decorators always require parentheses for now.** Allowing bare `@pack.interpreter` later is backwards-compatible, so it can be added once the API settles.

## Reproducible rolls

- Seeded, version-stable RNG (don't rely on Python's `random` staying stable across versions; consider a counter-based or hash-based generator).
- Every roll yields a serializable record: formula, seed, every die (including dropped/rerolled), result, outcome, and library + pack versions.
- `verify(record)` replays the roll and checks it matches.
- Optional later: commit-reveal (publish a hash of the seed before rolling) for play-by-post fairness.

## System notes

- **PbtA:** `2d6+stat` → 10+ strong hit, 7–9 weak hit, 6 or less miss. Optional 12+ tier for advanced moves.
- **FitD:** roll Nd6, take the highest. 6 = full success, 4–5 = partial, 1–3 = failure. Two or more 6s = critical. With zero dice, roll 2d6 and take the lowest (no crit possible). Named rolls on the same dice read them differently: `fitd.action(n)` gives an outcome tier, `fitd.resist(n)` gives stress = 6 − highest (a crit clears 1 stress). Position/effect are out of scope (could be labels on the record).
- **WoD/Shadowrun:** success pools with options (10s explode, 1s cancel). Shadowrun glitch = ones > half the pool, critical glitch = glitch with zero hits.
- **Fate:** `4dF`, faces −1/0/+1, ladder adjectives.
- **Genesys:** symbol dice (`2A 1P 2D 1C`) with cancelling symbol pairs. Hardest pack, and the real test of arbitrary faces and named counters.

## Possible later addition (not in the initial project)

- An optional `[rules]` extra using the `rule-engine` PyPI package, so users can write interpret rules as safe string expressions (e.g. from YAML). It would be a thin adapter that compiles a string to a callable. That's possible without core changes as long as rules are callables and counters are readable as a mapping with declared names. Note: dotted names like `sr.ones` clash with its attribute syntax and would need mapping.

## Tooling

- Use **uv** for the project: create it with `uv init --lib astragal` (src layout under `src/astragal/`, `pyproject.toml`, build backend).
- Dev tools: **pytest**, **ruff** and **mypy**, added with `uv add --dev pytest ruff mypy`.
  - Tests: `uv run pytest`
  - Lint: `uv run ruff check .` (and `--fix` for auto-fixes)
  - Format: `uv run ruff format .`
  - Type check: `uv run mypy`
  - Configure all three in `pyproject.toml` (`[tool.pytest.ini_options]`, `[tool.ruff]`, `[tool.mypy]`).
- **mypy in strict mode on `src/` from the start** (`strict = true`, `files = ["src"]`). Ship a `py.typed` marker so plugin authors and library users get type information.
  - Express the callable contracts (interpret rules, aggregators, operators) as `Protocol`s or type aliases.
  - Type the decorators with `ParamSpec`/`TypeVar` so decorated functions keep their signatures. "Returns the function unchanged" should hold for the type checker too.
  - Type checking doesn't catch counter-name typos (string keys), so the runtime `requires`/`provides` validation is still needed.
- Optional extras (e.g. a future `[rules]` extra) go in `[project.optional-dependencies]` in `pyproject.toml`.
- Commit `uv.lock`. Build with `uv build`.

## Build order

1. Core grammar (Pratt parser) + plugin API with scoped registries
2. Arbitrary-face dice + named-counter results, plus a small example CLI app (`python -m astragal "4d6kh3"`) that grows with each later step and tries out the public API
3. Outcome tiers (interpret stage, `range_table`, callable rules)
4. Reproducible records (seeded RNG, record format, `verify`)
5. Packs: PbtA and FitD (simple, test the tier design) → Fate → WoD/Shadowrun → Genesys. First versions of PbtA and FitD already ship from step 3 (`astragal.packs.pbta`, `astragal.packs.fitd`), so step 5 polishes them (PbtA's 12+ advanced tier, FitD resistance rolls, a Python API like `fitd.action(n)`) before moving on.
