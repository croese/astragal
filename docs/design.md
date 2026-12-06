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
- Parser approach: a **Pratt parser**, where each operator declares its kind (prefix/infix/postfix/term) and precedence. A *term* takes no operands and stands alone as a value (`dF`, one Fate die); it was added in step 5 for named dice. It suits syntax added at runtime better than grammar-file tools like Lark.
- The lexer takes the **longest registered symbol** at each point, so `4d6kh3` needs no spaces. A symbol that ends in a letter only matches **where a word ends** (letters, `.` and `_` continue a word): `r` matches in `2d6r1` but not at the start of `roll`, so a typo is one unknown word that can get a "did you mean", rather than pieces of other operators. The cost: two letter operators can't touch (`4d6kh1kl1`, not `4d6khkl1`).

## Dice and results

[dice.md](dice.md) explains the face model with examples.

- Dice are a **list of faces, where a face can be any value**, not just integer sides (needed for Fate's −1/0/+1 and Genesys symbol dice).
- Results are **named counters** (name → int) rather than a single number:
  - `3d6+2` → `{"total": 13}`
  - `8d10>=8` → `{"successes": 3, "ones": 1}`
  - Genesys → `{"success": 1, "advantage": 2, "triumph": 0, "despair": 1}`
- Each face contributes to one or more counters, and aggregation adds them up (like `collections.Counter`).
- Cancellation (Genesys success/failure, WoD 1s cancelling successes) is an aggregation rule applied after summing.
- **Plain integer results must stay the easy case**: `1d20+5` should give something that acts like an int, without unpacking a dict.
  - A result is a read-only mapping of counters. When it has a `total`, it also supports `int(r)`, comparisons (`r >= 15`, `r == 13`), formatting and use as an index. It deliberately has no arithmetic: `r + 1` is a `TypeError` (write `int(r) + 1`), so a result is never silently turned into a bare int that has lost its other counters and its record. `int()` on a result without a `total` raises a clear error.
- Success counting (`8d10>=8` → `{"successes": 3}`) is in the core pack. System-specific extras (CofD's chance die, Shadowrun glitches) belong in packs.
- **Exploding and rerolling are core**, because many games use them (decided for step 5): `!` explodes the highest face and `!N` explodes N or higher (`10d10!` is CofD's 10-again, `10d10!9` its 9-again); `rN` rerolls dice showing N or lower until they don't, and `roN` rerolls them once. Replaced dice stay in the record, dropped by `r`/`ro`, and every new die goes through `ctx.roll`. A roll that would never end (`1d6r6`, `1d6!1`, `1d1!`) is a `RollError` before any reroll, naming the die; a merely long chain of explosions is stopped by the dice limit.
- **Dice other than numbered ones are named, and rolled with core's `d`** (step 5): a pack registers a die under a short name (`fate.die("F", FATE)`), and `4dF` and `dF` roll it, the same notation as `4d6` and `d6`. Die names clash like operator symbols, and the clash is found when the roller is built.
  - `pack.die` needs no new grammar beyond the term kind: it registers `dF` as a postfix operator (`4dF`, the count is its operand) and as a term (a bare `dF`). The lexer's longest match picks `dF` over `d`. Both declare the die's counters, so contracts are checked as for `d`.
  - A name is letters and `_`, starting with a letter. No digits, because operator symbols can't hold them (`4dF2` would be ambiguous, as `kh3` would be); in particular a name can never take over `d6`. Names of any length work, and several can roll one die (`A` and `ability`). Records show the die's own name (`die.name`), not the typed one.
  - Because of the lexer's word boundary, a letter operator right after a named die needs a space: `4dF kh2`, not `4dFkh2` (which is one unknown word). Genesys's Force die (Star Wars only) is out of scope, so Fate's `F` doesn't clash with it.
- **`+` on two pools makes one pool** (step 5): when both sides are still dice, `+` joins them instead of adding totals. For numbered dice the total is the same as before, but the dice stay dice, so `(2d6+1d8)kh1` works, and Genesys pools of several kinds of dice (`2dA+1dP+2dD+1dC genesys`) add up their symbol counters. A pool plus a number (`3d6+2`) adds totals as before.
  - So that the parse-time check still catches `(4d6>=5)+1` and `2dS+1`, contracts have a `pooled` key saying whether an operator's result is still dice: `Pooled.YES` for `d`, named dice and the keep/explode/reroll operators, `Pooled.JOIN` for `+`. `+` requires `total` on each side unless both sides are pools. Operators that don't declare it are assumed to return counters, which only matters for dice without a total.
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
- `requires` / `provides` declarations are **optional** on operators: `requires` (names each operand must have), `provides` (counters of the result), `outcomes` (outcome names of the result) `keeps` (what passes through from operands: nothing, counters, or all) `pooled` (whether the result is still a pool of dice; see the `+` decision above) and `requires_pool` (whether the operand must be dice, as for `kh`). They can be given directly on `@prefix`/`@infix`/`@postfix` or as a reusable `Contract`. Formula positions are kept on tree nodes so these errors point at the operator; core and outcome operators declare theirs, and undeclared operators are unchecked. Misuse is rejected when the formula is parsed: `(4d6>=5)+1` because `+` requires `total`, and `3d6 fitd + 2` because an operand carrying outcomes can only feed an operator that declares it keeps them (`+` would discard them). There is no special "must be outermost" grammar rule.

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
  - **Decided:** a SHA-256 counter generator (stdlib `hashlib`): each draw hashes the seed and a counter, and rejection sampling keeps dice unbiased. Rolls can't be predicted without the seed, which suits play-by-post fairness and commit-reveal. Known-answer tests pin its output so the algorithm can't change by accident.
  - **Versioning is by generator name, not by seed format.** A record stores the generator's name (`sha256-ctr/1`), and that name fixes the whole recipe: how the seed string becomes bytes (UTF-8), the byte layout that is hashed, and how a hash becomes a die face. Any change to any of these gets a new name, and old generators stay in the code so old records keep verifying. Seeds are plain non-empty strings; fresh ones are 32 hex characters from `secrets`. The full specification is in `rng.py`.
  - Python's `random` is not used at all (the temporary `StdlibRng` is removed). The `Rng` protocol stays so tests can inject fixed dice; a roll made with a custom `Rng` has no seed in its record and can't be verified.
- **One seed per roll**: each roll gets a fresh seed from `secrets`, or one passed in, so every record is self-contained. A roller-level seed (tests, the CLI's `--seed`) derives each roll's seed from it and the roll number, so it stays repeatable.
- Every roll yields a serializable record: formula, seed, every die (including dropped/rerolled), result, outcome, and library + pack versions.
  - Records have a format version (`astragal-record/1`) and are validated strictly when loaded, since they may come from untrusted users: exact keys (none missing, none extra), exact types (`true` is not a number), no duplicate JSON keys, no `NaN`. Loading checks only the shape; `verify` checks the dice.
  - **Records are plain data.** A record's dice are `DieRecord` snapshots (die name, face index, face label, dropped by) rather than live `RolledDie` objects linked to a pack's `Die`, so loading never has to rebuild a custom pack's dice, and `RollRecord.from_json(r.to_json()) == r` holds exactly. Code that needs real faces and counters gets them from pools while rolling.
  - When two operators pass over the same die (`4d6kh3 fitd`), the record keeps the first reason it was dropped: `RolledDie.drop` leaves an already-dropped die alone.
  - No timestamp: the same seed and formula always give an identical record. Apps can wrap records with their own metadata.
  - Packs record a version; shipped packs use the library's. A record lists the packs its formula used, rather than which pack wrote each value (outcome names already carry their pack).
- `verify(record)` replays the roll and checks it matches. It reports version differences rather than failing silently.
  - It builds a roller with **exactly** the packs the record lists: shipped packs by name, others passed with `packs=`. Packs the record doesn't list aren't loaded even if passed, since an extra pack could change how the formula parses. Pack names from a record only ever select from the fixed shipped catalog; they never import a module.
  - It replays with the generator and seed the record names, then compares the result (counters and outcomes), every `DieRecord` (die, index, label, dropped by), and the set of packs the formula used. Any difference fails; `problems` says what differed, e.g. `die 0: recorded d6 face '6' (index 5), replay gives d6 face '5' (index 4)`.
  - Library and pack version differences are `warnings` and don't fail a matching replay: the generator is pinned by name, so other versions should roll the same dice. When a replay doesn't match, the warnings are reported too, as a likely explanation.
  - A record with no seed (a custom `Rng`), an unknown generator, a pack that isn't available, or a formula that no longer parses or rolls can't be repeated: `ok` is False and `replay` is None.
  - The replay uses the dice limit too (`max_dice=`, default 1000), so an untrusted record can't make the verifier roll without bound.
- Several records in one file are **JSON Lines** (one record per line), which `load_records` reads, along with a single pretty-printed record. The CLI writes them with `--json` and checks a file with `--verify FILE` (`-` for stdin), exiting 1 if any record doesn't match.
- Optional later: commit-reveal (publish a hash of the seed before rolling) for play-by-post fairness; see the [roadmap](#roadmap-after-010).

## System notes

- **PbtA:** `2d6+stat pbta` → 10+ strong hit, 7–9 weak hit, 6 or less miss. `pbta.adv` adds a 12+ tier for advanced moves, called "critical" since games name it differently. Both set `pbta.tier`, so only one can be used per roll.
- **FitD:** roll Nd6, take the highest. Only kept dice are read (in `4d6kl2 fitd`, the dice `kl` dropped don't count), and a pool with no kept dice uses the zero-dice rule. 6 = full success, 4–5 = partial, 1–3 = failure. Two or more 6s = critical. With zero dice, roll 2d6 and take the lowest (no crit possible). Two keywords read the same dice differently: `fitd` (an action roll) gives an outcome tier, and `fitd.resist` (a resistance roll) gives the counter `fitd.stress` = 6 − the die read, or −1 on a crit (it clears 1 stress). An assist die joins the pool: `(2d6+1d6) fitd`. Position/effect are out of scope (could be labels on the record).
- **Chronicles of Darkness (`cofd`):** d10 pool, each 8+ is a success, 5 or more successes is an exceptional success. Results are the counter `successes` (shared with core's `>=`) and the outcomes `cofd.tier` and `cofd.chance`.
  - The keyword does the agains itself, so the usual roll can't forget them: `8d10 cofd` is 10-again, `cofd 9` and `cofd 8` are 9- and 8-again, and `cofd 11` is no-again (no face reaches 11). It reuses core's `explode`.
  - `cofd.rote` rerolls each failed die of the first roll once; rerolls roll again like any die, and the failed dice stay in the record dropped by `cofd.rote`.
  - With no kept dice (`0d10 cofd`), the keyword rolls a chance die: one d10 where only a 10 succeeds and a 1 is a dramatic failure. It doesn't roll again, and rote doesn't apply to it.
  - Penalties are written into the count, so a pool that would go below zero has to be written `0d10`: `(3-5)d10` is an error from core's `d`.
  - Old World of Darkness, with a difficulty per roll and 1s cancelling successes, is out of scope.
- **Shadowrun 5e (`sr`):** d6 pool, 5s and 6s are hits, reported as `successes` like CofD. Glitch = more than half the dice show 1; critical glitch = a glitch with zero hits (outcomes `sr.glitch` and `sr.critical_glitch`). `12d6 sr 4` applies a limit of 4 to the hits; glitches still read every die, and a critical glitch looks at the hits rolled, not the limited ones. Edge's Rule of Six is core's `!` (`12d6! sr`), and its extra dice count towards glitches too.
- **Fate (`fate`):** `4dF+skill fate`. The `dF` die has faces `-`, `0` and `+` (three faces with the same odds as the real six-sided die). The `fate` keyword sets `fate.ladder` from the total: terrible (−2) up to legendary (+8); totals past either end keep the end's name. Shifts against a difficulty and invoking aspects are out of scope for now.
- **Genesys (`genesys`):** six symbol dice typed `dB` boost, `dA` ability, `dP` proficiency, `dS` setback, `dD` difficulty and `dC` challenge, with the rulebook's faces; a pool is written `2dA+dP+2dD+dC genesys`, joined by `+`.
  - Faces carry raw symbol counters (`genesys.success`, `.advantage`, `.triumph`, `.failure`, `.threat`, `.despair`); a triumph face also counts a success and a despair face a failure. Without the keyword, a pool adds up its symbols uncancelled.
  - The `genesys` keyword cancels: `genesys.success` and `genesys.advantage` become signed nets (negative means net failures or threat), triumph and despair are kept as they are, and the outcome `genesys.succeeded` is at least one net success. Dice of other systems in the pool are an error.
  - Upgrading dice and the Force die are out of scope.
- **The Wildsea (`wildsea`):** a pool of 1 to 6 d6s read by its highest die: 6 triumph, 4–5 conflict, 1–3 disaster (`wildsea.tier`, and `total` is the die read). Settled with the Wild Words SRD (wildwords-srd.com, "Dice, Pools & Rolls" and "Twists") and the Wildsea rulebook:
  - Doubles of any number give a twist on top of the result (`wildsea.twist`); triples and several 6s give nothing more.
  - A cut removes the highest results after the roll (`5d6 wildsea 2`; of equal dice the earlier is cut). Cut dice "are usually just discounted", so they don't count for twists either; they stay in the record dropped by `wildsea`.
  - With nothing to read (no dice, a cut that removes them all, or no kept dice), the rulebook's rule for having nothing to draw from applies: roll 1d6 and count a triumph as a conflict (`wildsea.fallback`). That die isn't cut.
  - More than 6 kept dice is an error.

## Known gaps

None open. Both found in step 5 were closed in step 6, before the first release:

- **Pool operators check for a pool when parsing.** A contract can say `requires_pool=True`: the operand (an infix operator's left side) must be dice. Core's `kh`, `kl`, `!`, `r`, `ro`, `>=` and `<=` and the pool-reading keywords (`fitd`, `cofd`, `sr`, `wildsea`, ...) declare it, so `(2d6+1)kh1` and `3 fitd` fail before rolling. An operator that declares a result but not `pooled` is taken to return counters, so packs that return a pool must declare `pooled=Pooled.YES`. The operators keep their own check when rolled, for operands of unknown shape.
- **Rule functions declare what they read with `@reads(...)`.** `@reads("total")` wraps a function with the names it reads, so a keyword whose rules all declare is checked when parsing; `@reads()` reads only the dice. It replaces giving a rule a `requires` attribute by hand, which strict mypy refuses on a function.

## Roadmap (after 0.1.0)

Ideas that came up while building, kept for later. None is promised; each would be an addition, not a breaking change, unless it says otherwise.

**Notation**

- **Letter operators straight after a named die**: `4dFkh2` is one unknown word today, so it needs a space (`4dF kh2`). The lexer could let a letter symbol match inside a word when the rest of the word is itself a known symbol.
- **`d%`** for a d100, as a term and a postfix operator (`d%`, `2d%`), which some players write.
- **d66 and table rolls**: two d6 read as tens and units (11–66), for random tables like the Wildsea's weather table.
- **Named values** like `2d6+@might`, so a formula can refer to a character's stats instead of their numbers.
- **Bare decorators** (`@pack.term` without parentheses); see [Decorators and registries](#decorators-and-registries).

**Packs**

- **Fate shifts**: `4dF+3 fate 2` reports the shifts against a difficulty of 2 (here 1, or a tie or a failure), next to the ladder. Invoking aspects stays out of scope.
- **Genesys**: upgrading and downgrading dice (ability to proficiency, difficulty to challenge), and the Force die from the Star Wars games. A Force die would need a name that doesn't clash with Fate's `dF`.
- **FitD position and effect**, as labels on the record rather than dice rules.
- **CofD pools below zero**: `(3-5)d10 cofd` is an error from core's `d`; the pack could treat a negative count as a chance die, like `0d10`.
- **Old World of Darkness**, with a difficulty per roll and 1s cancelling successes, as its own pack.
- **Rules to confirm against the books**, each a one-line change if wrong: a CofD chance die showing 10 doesn't roll again; Shadowrun's Rule of Six dice count towards glitches; the Wildsea's 6-dice limit counts kept dice (`8d6kh6 wildsea` is allowed), not dice rolled.

- **Core's dice operations for pack authors**: core's `explode`, `reroll` and `keep_highest` are internal, though the shipped packs use them (CofD's 10-again calls `explode`). A pack that wants exploding dice inside its own keyword has to write it. Making them public (say `astragal.ops.explode(ctx, pool, at_least)`) would help, if pack authors ask for it.

**Command line**

- **A short display for symbol dice**, e.g. `P: AA` for a proficiency die showing two advantages, since `genesys.proficiency: advantage+advantage` makes long lines. Records keep the full names.
- **Fewer "did you mean" suggestions** as more packs ship: `pbat` already suggests `pbta`, `pbta.adv` and `fate`. Showing only the closest, or only those within the same pack, would keep hints short.

**Records and rules**

- **Commit-reveal**: publish a hash of the seed before rolling, so a play-by-post player can show they didn't pick a favourable seed.
- **An optional `[rules]` extra** using the `rule-engine` PyPI package, so users can write interpret rules as safe string expressions (e.g. from YAML). It would be a thin adapter that compiles a string to a callable. That's possible without core changes as long as rules are callables and counters are readable as a mapping with declared names. Note: dotted names like `sr.ones` clash with its attribute syntax and would need mapping.

Probability analysis (exact distributions) stays a non-goal; libraries like `icepool` and `dyce` do it well.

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
5. Packs: PbtA and FitD (simple, test the tier design) → Fate → Chronicles of Darkness and Shadowrun 5e → Genesys → The Wildsea. First versions of PbtA and FitD already ship from step 3 (`astragal.packs.pbta`, `astragal.packs.fitd`), so step 5 polishes them (PbtA's 12+ advanced tier, FitD resistance rolls) before moving on. Pack keywords beyond the pack's own name are dotted (`pbta.adv`, `fitd.resist`). The planned Python helpers like `fitd.action(n)` were dropped: a formula string is the API, and records and `verify` need one anyway. Step 5 first adds the core pieces the packs need (exploding and rerolling, named dice, `+` joining pools) and ends with a guide for pack authors ([packs.md](packs.md)).
6. First release, 0.1.0, on PyPI (done: released 2026-12-06). The library covers its three goals, so the work is deciding what's public and documenting it, after closing the known gaps.
   - **Known gaps first** (done; see [Known gaps](#known-gaps)): operators that need a pool say so in their contract (`requires_pool`), so `(2d6+1)kh1` and `(2d6+1) fitd` fail when parsed; and a `@reads(...)` decorator lets a plain rule function declare what it reads. Both are additions to the pack API, so they go in before it's published.
   - **Public API** (done): everything a library user or pack author needs is importable from `astragal` itself, including the pack-guide names (`RollContext`, `Pool`, `Value`, `as_result`, `RolledDie`, `RuleInput`, `Rule`, `range_table`, `first_match`, `reads`). `__all__` is pinned by a test. Shipped packs come from `astragal.packs` (`from astragal.packs import fitd`), which loads each pack's module only when it's asked for; the pack modules moved to the internal `astragal._packs`, since modules named like their packs made `from astragal.packs import fitd` return the module or the pack depending on import order. `Roller.parse` stays public for checking a formula without rolling, but its tree is opaque: only its `str()` is documented. The top-level names, `astragal.packs`, the record format (`astragal-record/1`) and the generator (`sha256-ctr/1`) are the public interface; other modules are internal. FitD's `fitd.crit` outcome became `fitd.critical`, so no outcome name is abbreviated.
   - **Command line** (done): installed as `astragal` (`[project.scripts]`), with `python -m astragal` still working. `--json` records are the format for programs; the text output is for people and may change. Exit status 0 means everything rolled or verified, 1 a failed formula or record, 2 a usage error. `--help` lists the shipped packs and their keywords, generated from the packs. `--pack module:attribute` adds the current folder to the import path first, since an installed command, unlike `python -m`, doesn't.
   - **Docs** (done): a README for PyPI with absolute links to the release's tag, a CLI guide ([cli.md](cli.md)) and a changelog (`CHANGELOG.md`).
   - **Packaging** (done): PyPI metadata (classifiers, keywords, project links) and version 0.1.0. The wheel holds only the package; the sdist also carries the tests, docs and changelog (`[tool.uv.build-backend] source-include`), and its tests pass when it's unpacked on its own. uv_build adds an unchanged `pyproject.toml.orig` to the sdist, which is harmless.
   - **Release** (done): a TestPyPI dry run of 0.1.0, then the GitHub release `v0.1.0`, which published to PyPI through the workflow; `uvx astragal "4d6kh3"` works from PyPI.
   - **Versioning:** 0.x follows semantic versioning loosely: a minor version may break the API, and the changelog says how. Records stay verifiable across versions, since the generator is pinned by name.
