# astragal — architecture

How the modules fit together, as of build step 3. [design.md](design.md) says *why*;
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
        shipped["packs/pbta.py, packs/fitd.py<br/>SHIPPED catalog in packs/__init__.py"]
        pack["pack.py<br/>Pack, @prefix / @infix / @postfix,<br/>outcome(), PrefixImpl / InfixImpl / PostfixImpl"]
    end

    subgraph parsing["Parsing: string to tree"]
        check["check.py<br/>check(): requires / provides"]
        parser["parser.py<br/>Parser (Pratt)"]
        lexer["lexer.py<br/>Lexer, Token"]
        tree["tree.py<br/>Number, Prefix, Infix, Postfix"]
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
        rng["rng.py<br/>Rng, StdlibRng"]
    end

    subgraph foundation["Foundation: imports nothing from astragal"]
        operators["operators.py<br/>Operator, Kind, Arg, Precedence, Keeps"]
        names["names.py<br/>is_value_name"]
        errors["errors.py"]
    end

    main --> roller
    roller --> parser
    roller --> check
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
| `Result` | Named counters (`total`, `successes`), int-like when there is a `total`, plus `.outcomes`. | result.py | by arithmetic, `>=`, outcome operators, and at the end of each roll |
| `Outcomes` | Named interpret values (`pbta.tier`: `"weak hit"`, `sr.glitch`: `True`). Never summed; separate from counters. | result.py | by outcome operators (step 3) |
| `Value` | `Pool \| Result`: what flows between operator functions. | values.py | n/a (a type) |
| `Rule` | Any callable `(RuleInput) -> outcome value or None`. None means "doesn't apply". | rules.py | by pack authors, or `range_table` / `first_match` |
| `Contract` | The optional `requires` / `provides` / `outcomes` / `keeps` declarations on an operator. | pack.py (stored on `Operator`) | by pack authors |
| `Shape` | What the checker knows a value will carry (counter and outcome names), or unknown. | check.py | per tree node, at parse time |
| `RuleInput` | What a rule reads: a `Result` (counters, outcomes, int-like) plus the dice behind it. | rules.py | when an outcome operator runs a rule |
| `RollRecord` | Formula, result, and every die in its final state. Grows in step 4. | roller.py | per `roll_record()` |

## 5. The design pipeline, and what exists so far

| Stage (design.md) | Where it is | Status |
|---|---|---|
| parse | `lexer.py`, `parser.py` → `tree.py` | done (step 1) |
| roll | `evaluate.py`, `context.py`, operator functions in packs | done (step 2) |
| aggregate | `Pool.to_result()` (sum counters); `>=`/`<=` count successes | basic; cancellation rules come with packs |
| interpret | `Result.outcomes`, `rules.py`, `Pack.outcome` | done (step 3) |
| record | `RollRecord` (formula, result, dice) | minimal; step 4 adds seed, versions, `verify` |
| `requires` / `provides` checks | `check.py`, contracts on `Operator` | done (step 3): `(4d6>=5)+1` and `3d6 fitd + 2` fail when parsed; undeclared operators are unchecked |
