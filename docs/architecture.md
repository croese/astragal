# astragal — architecture

How the modules fit together, as of build step 5. [design.md](design.md)
says *why*; this says *where*. Update it when the structure changes. For how seeds become
dice, see [randomness.md](randomness.md); for what a die and its faces are, see
[dice.md](dice.md); for writing a pack of your own, see [packs.md](packs.md); for the
`astragal` command, see [cli.md](cli.md).

## 1. The layers

Each box is a module in `src/astragal/`. Arrows point from a module to what it imports.
Lower layers never import higher ones.

```mermaid
flowchart TB
    subgraph front["Front door"]
        roller["roller.py<br/>Roller"]
        main["__main__.py<br/>CLI"]
        verify["verify.py<br/>verify(), Verification"]
    end

    subgraph plugins["Plugins"]
        core["_packs/core.py<br/>the core pack: + - * / d kh kl ! r ro >= <="]
        shipped["_packs/pbta.py, fitd.py, fate.py,<br/>cofd.py, sr.py, genesys.py,<br/>wildsea.py<br/>loaded by name from packs.py (SHIPPED)"]
        pack["pack.py<br/>Pack, @prefix / @infix / @postfix / @term,<br/>outcome(), die(), PrefixImpl / … / TermImpl"]
    end

    subgraph parsing["Parsing: string to tree"]
        check["check.py<br/>check(): requires / provides"]
        parser["parser.py<br/>Parser (Pratt)"]
        lexer["lexer.py<br/>Lexer, Token"]
        tree["tree.py<br/>Number, Term, Prefix, Infix, Postfix"]
    end

    subgraph rolling["Rolling: tree to result"]
        evaluate["evaluate.py<br/>evaluate()"]
        context["context.py<br/>RollContext"]
        values["values.py<br/>Pool, Value"]
    end

    subgraph interpret["Interpret: values to outcomes"]
        rules["rules.py<br/>Rule, RuleInput,<br/>range_table, first_match"]
    end

    subgraph data["Data"]
        dice["dice.py<br/>Face, Die, RolledDie"]
        result["result.py<br/>Result, Outcomes"]
        rng["rng.py<br/>Rng, HashRng, new_seed"]
        record["record.py<br/>RollRecord, DieRecord,<br/>to_json / from_json"]
    end

    subgraph foundation["Foundation: imports nothing from astragal"]
        operators["operators.py<br/>Operator, Kind, Arg, Precedence, Keeps, Pooled"]
        names["names.py<br/>is_value_name"]
        version["version.py<br/>__version__, from package metadata"]
        errors["errors.py"]
    end

    main --> roller
    roller --> parser
    roller --> check
    roller --> rng
    roller --> version
    roller --> record
    main --> record
    verify --> roller
    verify --> record
    verify --> shipped
    record --> dice
    record --> result
    check --> tree
    roller --> evaluate
    roller --> core
    core --> pack
    shipped --> pack
    main --> shipped
    evaluate --> pack
    evaluate --> tree
    evaluate --> context
    pack --> context
    pack --> operators
    pack --> rules
    parser --> lexer
    parser --> tree
    tree --> operators
    rules --> values
    context --> values
    context --> rng
    values --> dice
    values --> result
    dice --> rng
    dice --> names
    result --> names
```

The two halves meet in only three places:

- **Parsing** (`lexer`, `parser`, `tree`) knows operators only as *syntax*
  (`Operator`: symbol, kind, precedence). It never imports dice, results or rolling.
- **Rolling** (`context`, `values`, `dice`, `result`) never sees a formula string.
- They meet in **`pack.py`**, which pairs each `Operator` with the function that runs
  it, in **`evaluate.py`**, which walks a tree and calls those functions, and in
  **`roller.py`**, which wires everything together.

`errors.py` is imported almost everywhere; its arrows are left out to keep the
diagram readable.

## 2. Two moments: building a roller, and rolling

Most confusion comes from mixing these up. Some work happens **once**, when a
`Roller` is built; the rest happens on **every roll**.

```mermaid
flowchart LR
    subgraph once["Once: Roller(packs=[...])"]
        direction TB
        p1["core + your packs"] --> p2["check duplicate pack names"]
        p2 --> p3["seal every pack"]
        p3 --> p4["Parser: operator tables<br/>starts / follows,<br/>conflicts → PackConflictError"]
        p4 --> p5["Lexer: all symbols,<br/>longest first"]
        p3 --> p6["Implementations:<br/>Operator → function"]
    end

    subgraph each["Every roll: roller.roll(formula)"]
        direction TB
        r1["formula string"] --> r2["Lexer → tokens"]
        r2 --> r3["Parser → tree"]
        r3 --> r3b["check(): contracts fit?<br/>→ FormulaCheckError"]
        r3b --> r4["new RollContext<br/>rng, dice limit, dice list"]
        r4 --> r5["evaluate(tree)"]
        r5 --> r6["Result"]
    end

    once -.->|"tables reused"| each
```

## 3. One roll, step by step

`roller.roll_record("4d6kh3+2")`, which parses to `(+ (kh (d 4 6) 3) 2)`:

```mermaid
sequenceDiagram
    participant R as Roller
    participant P as Parser / Lexer
    participant E as evaluate()
    participant C as RollContext
    participant K as core pack functions

    R->>P: parse("4d6kh3+2")
    P-->>R: tree (+ (kh (d 4 6) 3) 2)
    R->>C: new context (rng, max_dice)
    R->>E: evaluate(tree)
    Note over E: operands first, bottom-up
    E->>K: roll_many(ctx, 4, 6)
    K->>C: ctx.roll(d6, 4)
    C-->>K: Pool of 4 RolledDie (serials 0-3)
    K-->>E: Pool
    E->>C: observe(Pool)
    E->>K: keep_highest(ctx, Pool, 3)
    K-->>E: Pool, lowest die dropped_by="kh"
    E->>C: observe(Pool): records the drop
    E->>K: add(ctx, Pool, Result{total: 2})
    Note over K: as_result(Pool) sums kept dice
    K-->>E: Result{total: 16}
    E-->>R: Result{total: 16}
    R-->>R: RollRecord(formula, result, a DieRecord per die in ctx.dice)
```

### The roll context

Every operator function gets a `RollContext` as its first argument (`ctx`). The roller
makes a fresh one for each roll and throws it away afterwards: it is the roll's scratch
space, and nothing in it outlives the roll except the dice it hands to the record.

| Part | What it is | Who uses it |
|---|---|---|
| `ctx.roll(die, count)` | Rolls `count` of a `Die` and returns them as a `Pool`. Gives each die its serial and adds it to the trace. | Any operator that makes dice: core's `d`, exploding dice, FitD's zero-dice rule |
| `ctx.observe(value)` | Shows the context newer copies of dice, e.g. dropped ones (next section). | The evaluator, for every value; an operator that drops dice and returns a `Result` |
| `ctx.dice` | The trace: every die rolled so far, in roll order, in its latest observed state. | The roller, to build the record |
| `ctx.dice_rolled` | How many dice have been rolled so far. | Mostly the limit check |
| `ctx.max_dice` | The dice limit for this roll (default 1000, set on the `Roller`). | `ctx.roll` |
| `ctx.rng` | The roll's generator: a `HashRng` for the roll's seed, or a test's fixed one. | `ctx.roll`, through `Die.roll` |

**Rule for pack authors: every die goes through `ctx.roll`.** That one call does three
jobs at once, and skipping it breaks all three:

1. **Reproducible**: the die takes the next draw from the roll's seeded generator, so
   the roll can be repeated and verified. A die from Python's `random` would come out
   different on replay, and `verify` would report the roll as not matching.
2. **Limited**: it counts towards `max_dice` and raises `RollError` *before* rolling if
   the limit would be passed. That's what stops `999999999d6`, or a long chain of
   exploding dice, from running away.
3. **Recorded**: the die gets a serial and a slot in the trace, so it appears in the
   record, even if it's later dropped or only used as a number (the d4 in `(1d4)d6`).

Calling `ctx.rng.randbelow` directly would keep the roll reproducible but skip the
limit and the record, so don't. An operator never needs the context for anything
else: values come in as arguments and go out as the return value.

Worked examples: core's exploding and rerolling operators (`!`, `r`, `ro` in
[`_packs/core.py`](../src/astragal/_packs/core.py)) roll each new die through `ctx.roll`,
and [`tests/test_example_pack.py`](../tests/test_example_pack.py) has an `adv` operator
that rolls a second die the same way.

### How each die's final state reaches the record

A record shows every die, including dropped ones and who dropped them. Getting that
right takes three ideas.

**1. Dice never change; dropping makes a copy.** `RolledDie` is frozen. `kh` doesn't
mark a die dropped in place: `rolled.drop("kh")` returns a *new* `RolledDie` with
`dropped_by="kh"`, and `kh` returns a new `Pool` holding the copies. The old pool and
its dice are untouched. Nothing can be changed behind another operator's back, but a
die's latest state lives only in whichever value is newest.

**2. The context keeps one slot per die, and `observe` updates it.** When
`RollContext.roll` rolls a die, it gives the die a `serial` (0, 1, 2, …) and stores it
in slot `serial` of its list. That list is the roll's trace (`ctx.dice`). To see a
die's newer state, the context has to be *shown* the copy: `ctx.observe(value)` takes
each die in a pool and puts it in its slot. It checks that the slot holds the same die
with the same face first, so a stray or invented die can't overwrite another.

The evaluator calls `observe` on **every value it computes**, so whatever an operator
returns gets seen. Operators don't usually need to think about it.

**3. The exception: an operator that drops dice and returns a `Result`.** The evaluator
only observes what the operator returns. FitD reads only its highest die, so it marks
the others dropped by `fitd`, then returns a `Result` (a total and outcomes) that has no
dice in it. The evaluator would never see the marked pool, so FitD calls
`ctx.observe(...)` itself. A pack operator that does the same thing needs that one line.

Here is `4d6kh3 fitd` with seed `astragal`, whose dice are 5, 4, 1, 3:

| Step | Value returned | Who observes | Trace after (slots 0–3) |
|---|---|---|---|
| `4d6` | `Pool` 5 4 1 3 | evaluator | 5 · 4 · 1 · 3 |
| `kh 3` | `Pool` 5 4 (1) 3 | evaluator | 5 · 4 · 1 *kh* · 3 |
| `fitd`, inside | marks all but the 5 | **FitD itself** | 5 · 4 *fitd* · 1 *kh* · 3 *fitd* |
| `fitd`, returns | `Result` 5, partial success | evaluator (no dice, nothing to do) | unchanged |

FitD also passes over the 1, which `kh` already dropped. `drop` leaves an
already-dropped die alone, so the record keeps the real reason, `kh`. (Before step 4,
piece 3, the 1 wrongly showed as dropped by `fitd`.)

**Then the snapshot.** When the roll is done, the roller turns each `RolledDie` in the
trace into a `DieRecord`: die name, face index, face label, and dropped by. A
`RolledDie` points at a live `Die`, with all its faces and counters from some pack. A
`DieRecord` is plain data, frozen at that moment, with no links to anything. That makes
it safe to save, load and compare (`RollRecord.from_json(r.to_json()) == r`), and a
loaded record never needs the pack that made its dice. While a roll is in progress,
operators and rules work with `RolledDie`; once it's over, the record holds only
`DieRecord`s.

```mermaid
flowchart LR
    roll["ctx.roll<br/>RolledDie, serial n"] --> slot["trace slot n"]
    op["operator returns<br/>Pool with dropped copies"] -->|"evaluator: observe"| slot
    fitd["operator drops, returns Result<br/>(e.g. fitd)"] -->|"calls observe itself"| slot
    slot -->|"roll finished"| snap["DieRecord<br/>plain-data snapshot"] --> rec["RollRecord"]
```

## 4. Names that are easy to mix up

| Name | What it is | Lives | Made |
|---|---|---|---|
| `Operator` | The *syntax* of an operator: symbol, kind, precedence, owning pack. No behaviour. | operators.py | when a decorator line runs |
| operator function / `…Impl` | The *behaviour*: what runs at roll time. `InfixImpl` etc. are the Protocols it must match. | pack.py (types), _packs/*.py (functions) | by pack authors |
| `Pack` | A named bundle of operators and their functions. | pack.py | per game system |
| `Roller` | What users hold: core + chosen packs, a parser and an rng. | roller.py | once, reused |
| `RollContext` | One roll's scratch space: rng, dice limit, dice rolled so far. Passed to every operator function. | context.py | per roll |
| `Face` | One side of a die: label, optional number, counters it adds. See dice.md. | dice.py | when a die is defined |
| `Die` | A kind of die (d6, dF): name and faces. | dice.py | when a die is defined |
| `RolledDie` | One die after rolling: which face, serial, dropped or not. | dice.py | per die rolled |
| `Pool` | Dice that are still dice, so `kh` can drop and `>=` can count them. | values.py | by dice operators |
| `Result` | Named counters (`total`, `successes`), int-like when there is a `total`, plus `.outcomes`. | result.py | by arithmetic, `>=`, outcome operators, and at the end of each roll |
| `Outcomes` | Named interpret values (`pbta.tier`: `"weak hit"`, `sr.glitch`: `True`). Never summed; separate from counters. | result.py | by outcome operators (step 3) |
| `Value` | `Pool \| Result`: what flows between operator functions. | values.py | n/a (a type) |
| `Rule` | Any callable `(RuleInput) -> outcome value or None`. None means "doesn't apply". | rules.py | by pack authors, or `range_table` / `first_match` |
| `Contract` | The optional `requires` / `provides` / `outcomes` / `keeps` / `pooled` declarations on an operator. | pack.py (stored on `Operator`) | by pack authors |
| `Shape` | What the checker knows a value will carry (counter and outcome names), or unknown. | check.py | per tree node, at parse time |
| `RuleInput` | What a rule reads: a `Result` (counters, outcomes, int-like) plus the dice behind it. | rules.py | when an outcome operator runs a rule |
| `RollRecord` | Formula, result, every die in its final state, the seed and generator, and the library and pack versions. Plain data: saves to and loads from JSON (`astragal-record/1`). | record.py | per `roll_record()` |
| `Verification` | What `verify(record)` found: `ok`, the `problems` that made it fail, version `warnings`, and the `replay` record. | verify.py | per `verify()` |
| `DieRecord` | A die in a record: die name, face index, face label, and the operator that dropped it. A plain-data snapshot of a `RolledDie`, with no link to the die's faces. | record.py | per die in a record |
| `HashRng` | The version-stable generator: a seed's numbered draws, turned into die faces. See randomness.md. | rng.py | per roll |

## 5. The design pipeline, and what exists so far

| Stage (design.md) | Where it is | Status |
|---|---|---|
| parse | `lexer.py`, `parser.py` → `tree.py` | done (step 1) |
| roll | `evaluate.py`, `context.py`, operator functions in packs | done (step 2) |
| aggregate | `Pool.to_result()` (sum counters); `>=`/`<=` count successes; packs read pools their own way | done (step 5): highest die (FitD, Wildsea), counted successes (CofD, Shadowrun), cancelling symbols (Genesys) |
| interpret | `Result.outcomes`, `rules.py`, `Pack.outcome` | done (step 3) |
| record | `RollRecord`, `DieRecord`, `load_records`, `HashRng`, `verify` | done (step 4); the CLI saves records (`--json`) and checks them (`--verify`) |
| `requires` / `provides` checks | `check.py`, contracts on `Operator` | done (step 3): `(4d6>=5)+1` and `3d6 fitd + 2` fail when parsed; undeclared operators are unchecked. Step 5 added `pooled`, so `+` can join pools of symbol dice |
| packs | `_packs/` (seven shipped, loaded through `astragal.packs`), the guide in [packs.md](packs.md) | done (step 5) |
| public API | `__init__.py` (`__all__`, pinned by a test), `packs.py` for shipped packs; other modules are internal | done (step 6) |
