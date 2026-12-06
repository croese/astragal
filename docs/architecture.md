# astragal — architecture

How the modules fit together, as of build step 2. [design.md](design.md) says *why*;
this says *where*. Update it when the structure changes.

## 1. The layers

Each box is a module in `src/astragal/`. Arrows point from a module to what it imports.
Lower layers never import higher ones.

```mermaid
flowchart TB
    subgraph front["Front door"]
        roller["roller.py<br/>Roller, RollRecord"]
        main["__main__.py<br/>CLI"]
    end

    subgraph plugins["Plugins"]
        core["packs/core.py<br/>the core pack: + - * / d kh kl >= <="]
        pack["pack.py<br/>Pack, @prefix / @infix / @postfix,<br/>PrefixImpl / InfixImpl / PostfixImpl"]
    end

    subgraph parsing["Parsing: string to tree"]
        parser["parser.py<br/>Parser (Pratt)"]
        lexer["lexer.py<br/>Lexer, Token"]
        tree["tree.py<br/>Number, Prefix, Infix, Postfix"]
    end

    subgraph rolling["Rolling: tree to result"]
        evaluate["evaluate.py<br/>evaluate()"]
        context["context.py<br/>RollContext"]
        values["values.py<br/>Pool, Value"]
    end

    subgraph data["Data"]
        dice["dice.py<br/>Face, Die, RolledDie"]
        result["result.py<br/>Result"]
        rng["rng.py<br/>Rng, StdlibRng"]
    end

    subgraph foundation["Foundation: imports nothing from astragal"]
        operators["operators.py<br/>Operator, Kind, Arg, Precedence"]
        errors["errors.py"]
    end

    main --> roller
    roller --> parser
    roller --> evaluate
    roller --> core
    core --> pack
    evaluate --> pack
    evaluate --> tree
    evaluate --> context
    pack --> context
    pack --> operators
    parser --> lexer
    parser --> tree
    tree --> operators
    context --> values
    context --> rng
    values --> dice
    values --> result
    dice --> rng
    result --> dice
```

The two halves meet in only three places:

- **Parsing** (`lexer`, `parser`, `tree`) knows operators only as *syntax*
  (`Operator`: symbol, kind, precedence). It never imports dice, results or rolling.
- **Rolling** (`context`, `values`, `dice`, `result`) never sees a formula string.
- They meet in **`pack.py`**, which pairs each `Operator` with the function that runs
  it, in **`evaluate.py`**, which walks a tree and calls those functions, and in
  **`roller.py`**, which wires everything together.

`errors.py` is imported almost everywhere; its arrows are left out to keep the
diagram readable. One small oddity: `result.py` imports `dice.py` only for
`is_counter_name()`. That helper could move to a module of its own if the
dependency ever gets in the way.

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
        r3 --> r4["new RollContext<br/>rng, dice limit, dice list"]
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
    R-->>R: RollRecord(formula, result, ctx.dice)
```

## 4. Names that are easy to mix up

| Name | What it is | Lives | Made |
|---|---|---|---|
| `Operator` | The *syntax* of an operator: symbol, kind, precedence, owning pack. No behaviour. | operators.py | when a decorator line runs |
| operator function / `…Impl` | The *behaviour*: what runs at roll time. `InfixImpl` etc. are the Protocols it must match. | pack.py (types), packs/*.py (functions) | by pack authors |
| `Pack` | A named bundle of operators and their functions. | pack.py | per game system |
| `Roller` | What users hold: core + chosen packs, a parser and an rng. | roller.py | once, reused |
| `RollContext` | One roll's scratch space: rng, dice limit, dice rolled so far. Passed to every operator function. | context.py | per roll |
| `Face` | One side of a die: label, optional number, counters it adds. | dice.py | when a die is defined |
| `Die` | A kind of die (d6, dF): name and faces. | dice.py | when a die is defined |
| `RolledDie` | One die after rolling: which face, serial, dropped or not. | dice.py | per die rolled |
| `Pool` | Dice that are still dice, so `kh` can drop and `>=` can count them. | values.py | by dice operators |
| `Result` | Named counters (`total`, `successes`), int-like when there is a `total`. | result.py | by arithmetic, `>=`, and at the end of each roll |
| `Value` | `Pool \| Result`: what flows between operator functions. | values.py | n/a (a type) |
| `RollRecord` | Formula, result, and every die in its final state. Grows in step 4. | roller.py | per `roll_record()` |

## 5. The design pipeline, and what exists so far

| Stage (design.md) | Where it is | Status |
|---|---|---|
| parse | `lexer.py`, `parser.py` → `tree.py` | done (step 1) |
| roll | `evaluate.py`, `context.py`, operator functions in packs | done (step 2) |
| aggregate | `Pool.to_result()` (sum counters); `>=`/`<=` count successes | basic; cancellation rules come with packs |
| interpret | — | step 3 (`range_table`, outcome operators like `fitd`) |
| record | `RollRecord` (formula, result, dice) | minimal; step 4 adds seed, versions, `verify` |
| `requires` / `provides` checks | — | not started: `(4d6>=5)+1` fails at roll time, not parse time (see design.md, "Plugins communicate through declared named values") |
