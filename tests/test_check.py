"""requires/provides: mistakes caught when a formula is parsed, before any dice roll."""

import pytest

from astragal import (
    FormulaCheckError,
    FormulaSyntaxError,
    Keeps,
    Pack,
    Pooled,
    Precedence,
    Roller,
)
from astragal._packs.core import core
from astragal.check import Shape, _shape, check
from astragal.context import RollContext
from astragal.operators import Kind, Operator
from astragal.rules import range_table
from astragal.values import Value

pbta = Pack("pbta")
pbta.outcome("pbta", rules={"pbta.tier": range_table({"10+": "hit", "..9": "miss"})})


def same(ctx: RollContext, operand: Value, arg: int | None) -> Value:
    return operand


loose = Pack("loose")
loose.postfix("same", precedence=Precedence.MODIFIER)(same)  # declares nothing

ROLLER = Roller([pbta, loose])


@pytest.mark.parametrize(
    ("formula", "message", "position"),
    [
        (
            "(4d6>=5)+1",
            "'+' needs 'total', but its left side (from '>=') has only 'successes'",
            8,
        ),
        ("1+(4d6>=5)", "'+' needs 'total', but its right side (from '>=') has only 'successes'", 1),
        (
            "(4d6>=5)d6",
            "'d' needs 'total', but its left side (from '>=') has only 'successes'",
            8,
        ),
        ("-(4d6>=5)", "'-' needs 'total', but its operand (from '>=') has only 'successes'", 0),
        ("2d6<=3+1", "'+' needs 'total', but its left side (from '<=') has only 'successes'", 6),
        # Operators that read dice need a pool (requires_pool).
        ("5kh1", "'kh' needs dice, but its operand is a number", 1),
        ("(2d6+1)kh1", "'kh' needs dice, but its operand (from '+') isn't dice any more", 7),
        (
            "(4d6>=5)kh1+1",
            "'kh' needs dice, but its operand (from '>=') isn't dice any more",
            8,
        ),
        ("3!", "'!' needs dice, but its operand is a number", 1),
        ("(1d6*2)r1", "'r' needs dice, but its operand (from '*') isn't dice any more", 7),
        ("5>=3", "'>=' needs dice, but its left side is a number", 1),
        ("(2d6 pbta)kh1", "'kh' needs dice, but its operand (from 'pbta') isn't dice any more", 10),
        # Outcome keywords declare requires from their rules: range_table reads total.
        (
            "4d6>=5 pbta",
            "'pbta' needs 'total', but its operand (from '>=') has only 'successes'",
            7,
        ),
        (
            "(2d6 pbta)*2",
            "'*' would discard the outcome 'pbta.tier' (from 'pbta'); "
            "outcome keywords go at the end of a formula",
            10,
        ),
        ("2d6 pbta pbta", "'pbta.tier' is already set (by 'pbta')", 9),
        # `+` joins two pools without totals, but these aren't both pools.
        (
            "(4d6>=5)+(2d6>=5)",
            "'+' needs 'total', but its left side (from '>=') has only 'successes'",
            8,
        ),
        (
            "(4d6>=5)+2d6",
            "'+' needs 'total', but its left side (from '>=') has only 'successes'",
            8,
        ),
    ],
)
def test_mistakes_are_caught_when_parsing(formula: str, message: str, position: int) -> None:
    with pytest.raises(FormulaCheckError) as info:
        ROLLER.parse(formula)
    assert info.value.message == message
    assert info.value.position == position


def test_check_errors_are_syntax_errors() -> None:
    # Code that already catches FormulaSyntaxError (like the CLI) handles these too.
    with pytest.raises(FormulaSyntaxError):
        ROLLER.parse("(4d6>=5)+1")


def test_caret_points_at_the_operator() -> None:
    with pytest.raises(FormulaCheckError) as info:
        ROLLER.parse("(4d6>=5) + 1")
    assert str(info.value).splitlines()[1:] == ["  (4d6>=5) + 1", "           ^"]


@pytest.mark.parametrize(
    "formula",
    [
        "3d6+2",
        "-d20+5*2",
        "4d6kh3+1",
        "8d10>=8",
        "(1d4)d6",
        "2d6+1 pbta",
        "4d6kh3 pbta",  # kh passes total through to pbta
        "(4d6>=5)same+1",  # `same` declares nothing: unknown, so `+` isn't checked
        "(2d6 pbta)same",
        "(2d6+1d8)kh1",
        "(2d6+1d8)>=8",
        "(2d6+1d8)kh1+2",
        "4d6kh3kl1",  # kh returns dice, so kl can read them
        "(2d6+1d8)!kh1>=4",
        "2d6r1!",
        "(5)same kh1",  # unknown shape: not checked when parsing
    ],
)
def test_valid_formulas_pass(formula: str) -> None:
    ROLLER.parse(formula)


def test_unknown_operand_does_not_hide_a_known_one() -> None:
    # The right side is unknown, but the left side is known to lack `total`.
    with pytest.raises(FormulaCheckError, match="its left side"):
        ROLLER.parse("(4d6>=5)+(1)same")


# The shapes the checker works out


def op(**contract: object) -> Operator:
    return Operator(symbol="x", kind=Kind.POSTFIX, precedence=10, pack="p", **contract)  # type: ignore[arg-type]


def shape_of(formula: str) -> Shape | None:
    return _shape(ROLLER._parser.parse(formula), formula)


def test_shapes() -> None:
    assert shape_of("3") == Shape(frozenset({"total"}), frozenset(), "a number")
    assert shape_of("4d6") == Shape(frozenset({"total"}), frozenset(), "'d'", pool=True)
    assert shape_of("4d6kh3") == Shape(frozenset({"total"}), frozenset(), "'kh'", pool=True)
    assert shape_of("2d6+1d8") == Shape(frozenset({"total"}), frozenset(), "'+'", pool=True)
    assert shape_of("2d6+1") == Shape(frozenset({"total"}), frozenset(), "'+'")
    assert shape_of("4d6>=5") == Shape(frozenset({"successes"}), frozenset(), "'>='")
    assert shape_of("2d6 pbta") == Shape(frozenset({"total"}), frozenset({"pbta.tier"}), "'pbta'")
    assert shape_of("2d6 same") is None


def test_check_function_is_usable_directly() -> None:
    tree = ROLLER._parser.parse("(4d6>=5)+1")  # the bare parser doesn't check
    with pytest.raises(FormulaCheckError):
        check(tree, "(4d6>=5)+1")


# Declaring contracts


def test_operator_contract_validation() -> None:
    with pytest.raises(ValueError, match="provides must be set too"):
        op(outcomes=frozenset({"p.x"}))
    with pytest.raises(ValueError, match="provides must be set too"):
        op(keeps=Keeps.ALL)
    with pytest.raises(ValueError, match="provides must be set too"):
        op(pooled=Pooled.YES)
    with pytest.raises(ValueError, match="only infix operators join pools"):
        op(provides=frozenset(), pooled=Pooled.JOIN)
    with pytest.raises(ValueError, match="has no operands, so it can't need a pool"):
        Operator(symbol="x", kind=Kind.TERM, precedence=1, pack="p", requires_pool=True)
    with pytest.raises(ValueError, match="invalid value name 'bad name'"):
        op(requires=frozenset({"bad name"}))
    with pytest.raises(ValueError, match=r"'p\.x' can't be both"):
        op(provides=frozenset({"p.x"}), outcomes=frozenset({"p.x"}))


def test_decorator_contracts() -> None:
    pack = Pack("p")
    pack.postfix("a", precedence=10)(same)
    pack.postfix("b", precedence=10, requires={"total"})(same)
    pack.postfix("c", precedence=10, keeps=Keeps.ALL)(same)
    pack.postfix("e", precedence=10, outcomes={"p.flag"})(same)
    a, b, c, e = pack.operators
    assert (a.requires, a.provides) == (None, None)  # declares nothing
    assert (b.requires, b.provides) == (frozenset({"total"}), None)  # result unknown
    assert (c.provides, c.keeps) == (frozenset(), Keeps.ALL)
    assert (e.provides, e.outcomes) == (frozenset(), frozenset({"p.flag"}))


def test_decorator_outcomes_must_be_namespaced() -> None:
    with pytest.raises(ValueError, match=r"must look like 'p\.something'"):
        Pack("p").postfix("x", precedence=10, provides=(), outcomes={"tier"})(same)


def test_outcome_keyword_contract() -> None:
    (keyword,) = pbta.operators
    assert keyword.requires == frozenset({"total"})
    assert keyword.provides == frozenset()
    assert keyword.outcomes == frozenset({"pbta.tier"})
    assert keyword.keeps is Keeps.ALL


def test_outcome_keyword_with_undeclared_rule_has_no_requires() -> None:
    pack = Pack("p")
    pack.outcome(
        "k",
        rules={"p.a": lambda roll: 1, "p.b": range_table({"1+": "x"})},
        optional={"p.a"},
    )
    (keyword,) = pack.operators
    assert keyword.requires is None  # the lambda doesn't declare, so don't guess
    assert keyword.outcomes == frozenset({"p.b"})  # optional outcomes aren't promised


def test_outcome_rules_may_read_earlier_outcomes() -> None:
    pack = Pack("p")
    pack.outcome(
        "k",
        rules={
            "p.tier": range_table({"7+": "hit", "..6": "miss"}),
            "p.again": range_table({"1+": "yes"}, counter="p.tier"),  # declares p.tier
        },
    )
    (keyword,) = pack.operators
    assert keyword.requires == frozenset({"total"})  # its own p.tier isn't required


def test_core_contracts() -> None:
    by_symbol = {(o.symbol, o.kind): o for o in core.operators}
    plus = by_symbol["+", Kind.INFIX]
    assert (plus.requires, plus.provides, plus.keeps, plus.pooled) == (
        frozenset({"total"}),
        frozenset(),  # joined symbol pools have no total; arithmetic keeps both sides'
        Keeps.COUNTERS,
        Pooled.JOIN,
    )
    assert by_symbol["d", Kind.INFIX].pooled is Pooled.YES
    needing = {o.symbol for o in core.operators if o.requires_pool}
    assert needing == {"kh", "kl", "!", "r", "ro", ">=", "<="}
    assert by_symbol["kh", Kind.POSTFIX].keeps is Keeps.ALL
    assert by_symbol[">=", Kind.INFIX].provides == frozenset({"successes"})
