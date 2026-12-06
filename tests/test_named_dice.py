"""Named dice (`pack.die`) and the term operator kind they use for a bare `dF`."""

import pytest

from astragal import (
    Die,
    Face,
    FormulaCheckError,
    FormulaSyntaxError,
    Kind,
    Pack,
    PackConflictError,
    Precedence,
    Roller,
    RollError,
    verify,
)
from astragal.context import RollContext
from astragal.operators import Operator
from astragal.values import Value
from fixed_rng import FixedRng

FATE = Die(
    "dF",
    (
        Face("-", -1, {"total": -1}),
        Face("0", 0, {"total": 0}),
        Face("+", 1, {"total": 1}),
    ),
)
MINUS, BLANK, PLUS = 0, 1, 2  # face indexes, for FixedRng

STAR = Die(
    "test.star",
    (Face("blank", None, {}), Face("star", None, {"test.stars": 1})),
)

test = Pack("test")
test.die("F", FATE)
test.die("S", STAR)
test.die("star", STAR)  # two names for one die
test.seal()


def roller(*indexes: int) -> Roller:
    return Roller([test], rng=FixedRng(*indexes))


# Parsing


@pytest.mark.parametrize(
    ("formula", "tree"),
    [
        ("dF", "dF"),
        ("4dF", "(dF 4)"),
        ("dF+2", "(+ dF 2)"),
        ("4dF+2", "(+ (dF 4) 2)"),
        ("2*4dF", "(* 2 (dF 4))"),  # dF binds like d
        ("-4dF", "(- (dF 4))"),
        ("(1d4)dF", "(dF (d 1 4))"),
        ("4dF kh2", "(kh (dF 4) 2)"),
        ("2dS!", "(! (dS 2))"),
        ("2dstar", "(dstar 2)"),
    ],
)
def test_parse(formula: str, tree: str) -> None:
    assert str(Roller([test]).parse(formula)) == tree


def test_letter_operators_need_a_space_after_a_named_die() -> None:
    # `dFkh` is one word to the lexer (see lexer.py); `4d6kh3` is fine because of the 6.
    with pytest.raises(FormulaSyntaxError, match="unknown operator 'dFkh'"):
        Roller([test]).parse("4dFkh2")


def test_a_term_is_a_whole_operand() -> None:
    with pytest.raises(FormulaSyntaxError):
        Roller([test]).parse("dF 3")


def test_case_mistakes_get_a_hint() -> None:
    with pytest.raises(FormulaSyntaxError, match="did you mean 'dF'"):
        Roller([test]).parse("4df")


# Rolling


@pytest.mark.parametrize(
    ("formula", "indexes", "total"),
    [
        ("dF", (PLUS,), 1),
        ("4dF", (PLUS, MINUS, PLUS, BLANK), 1),
        ("4dF+2", (PLUS, PLUS, PLUS, PLUS), 6),
        ("0dF", (), 0),  # no dice still has a total
        ("4dF kh2", (PLUS, MINUS, BLANK, PLUS), 2),  # Fate faces have values
        ("(1d3)dF", (1, PLUS, PLUS), 2),  # the d3 shows 2: two Fate dice
    ],
)
def test_roll(formula: str, indexes: tuple[int, ...], total: int) -> None:
    assert roller(*indexes).roll(formula) == total


def test_symbol_dice_add_up_their_counters() -> None:
    assert roller(1, 0, 1).roll("3dS") == {"test.stars": 2}


def test_symbol_pools_join() -> None:
    # Two names for one die, and a Fate die with a total: counters add up across them.
    assert roller(1, 1, 0).roll("2dS + 1dstar") == {"test.stars": 2}
    assert roller(1, PLUS, PLUS).roll("dS + 2dF") == {"test.stars": 1, "total": 2}


def test_record_shows_the_dies_own_name() -> None:
    record = roller(PLUS, MINUS).roll_record("2dF")
    assert [(d.die, d.face) for d in record.dice] == [("dF", "+"), ("dF", "-")]
    record = roller(1).roll_record("dstar")
    assert [(d.die, d.face) for d in record.dice] == [("test.star", "star")]
    assert record.packs == {"test": None}


def test_named_dice_records_verify() -> None:
    record = Roller([test]).roll_record("4dF+2", seed="fate")
    assert not verify(record).ok  # the test pack isn't shipped
    assert verify(record, packs=[test]).ok


@pytest.mark.parametrize(
    ("formula", "message"),
    [
        # Contracts are checked when parsing: the star die has no total.
        ("2dS + 1", "'\\+' needs 'total', but its left side \\(from 'dS'\\) has only 'test.stars'"),
        ("2dS>=1", "'>=' needs 'total'"),
        ("1 + 2dS", "'\\+' needs 'total', but its right side \\(from 'dS'\\)"),
        ("(2dS + dstar) * 2", "'\\*' needs 'total', but its left side \\(from '\\+'\\)"),
        ("(dS)dF", "'dF' needs 'total'"),
    ],
)
def test_contracts_are_checked(formula: str, message: str) -> None:
    with pytest.raises(FormulaCheckError, match=message):
        Roller([test]).parse(formula)


def test_symbol_dice_cant_be_kept_by_value() -> None:
    with pytest.raises(RollError, match="'kh' needs numbered faces"):
        roller(1, 0).roll("2dS kh1")


def test_negative_count() -> None:
    with pytest.raises(RollError, match="can't roll a negative number of dice"):
        Roller([test]).roll("(0-2)dF")


# Names


@pytest.mark.parametrize("name", ["", "2", "F2", "fate.F", "a b", "_F", "F-"])
def test_bad_die_names(name: str) -> None:
    with pytest.raises(ValueError, match="die name must be letters and '_'"):
        Pack("bad").die(name, FATE)


@pytest.mark.parametrize("name", ["F", "ability", "my_die", "Ä"])
def test_good_die_names(name: str) -> None:
    pack = Pack("good")
    pack.die(name, FATE)
    assert {op.symbol for op in pack.operators} == {f"d{name}"}
    assert {op.kind for op in pack.operators} == {Kind.POSTFIX, Kind.TERM}


def test_same_name_in_two_packs_clashes() -> None:
    other = Pack("other")
    other.die("F", FATE)
    with pytest.raises(PackConflictError, match="'dF' is defined twice"):
        Roller([test, other])


def test_same_name_twice_in_one_pack() -> None:
    pack = Pack("twice")
    pack.die("F", FATE)
    with pytest.raises(ValueError, match="already has postfix operator 'dF'"):
        pack.die("F", FATE)


# The term kind on its own


def test_term_decorator() -> None:
    pack = Pack("terms")

    @pack.term("pi", provides={"total"})
    def pi(ctx: RollContext) -> Value:
        return Roller().roll("3")

    assert Roller([pack]).roll("pi * 2") == 6


def test_term_and_prefix_cant_share_a_symbol() -> None:
    pack = Pack("clash")
    pack.term("x")(lambda ctx: Roller().roll("1"))
    with pytest.raises(ValueError, match="already has term operator 'x'"):
        pack.prefix("x", precedence=Precedence.PREFIX)(lambda ctx, operand: operand)


def test_terms_cant_require_names() -> None:
    with pytest.raises(ValueError, match="has no operands, so it can't require names"):
        Operator(symbol="x", kind=Kind.TERM, precedence=1, pack="p", requires=frozenset({"total"}))
