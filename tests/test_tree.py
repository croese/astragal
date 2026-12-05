import pytest

from astragal.operators import Arg, Kind, Operator, Precedence
from astragal.tree import Infix, Number, Postfix, Prefix

PLUS = Operator(symbol="+", kind=Kind.INFIX, precedence=Precedence.SUM, pack="core")
NEG = Operator(symbol="-", kind=Kind.PREFIX, precedence=Precedence.PREFIX, pack="core")
DICE = Operator(symbol="d", kind=Kind.INFIX, precedence=Precedence.DICE, pack="core")
KEEP = Operator(
    symbol="kh", kind=Kind.POSTFIX, precedence=Precedence.MODIFIER, pack="core", arg=Arg.OPTIONAL
)


def test_str_is_s_expression() -> None:
    tree = Infix(PLUS, Postfix(KEEP, Infix(DICE, Number(4), Number(6)), 3), Prefix(NEG, Number(2)))
    assert str(tree) == "(+ (kh (d 4 6) 3) (- 2))"


def test_postfix_without_arg() -> None:
    assert str(Postfix(KEEP, Number(1))) == "(kh 1)"


def test_nodes_compare_by_value() -> None:
    assert Infix(DICE, Number(3), Number(6)) == Infix(DICE, Number(3), Number(6))


@pytest.mark.parametrize("symbol", ["", "k h", "d6", "(", "x)"])
def test_rejects_bad_symbols(symbol: str) -> None:
    with pytest.raises(ValueError):
        Operator(symbol=symbol, kind=Kind.INFIX, precedence=1, pack="p")


@pytest.mark.parametrize("precedence", [0, -5])
def test_rejects_precedence_below_one(precedence: int) -> None:
    with pytest.raises(ValueError, match="at least 1"):
        Operator(symbol="x", kind=Kind.INFIX, precedence=precedence, pack="p")


def test_arg_only_on_postfix() -> None:
    with pytest.raises(ValueError, match="only postfix"):
        Operator(symbol="x", kind=Kind.INFIX, precedence=1, pack="p", arg=Arg.OPTIONAL)


def test_right_assoc_only_on_infix() -> None:
    with pytest.raises(ValueError, match="associativity"):
        Operator(symbol="x", kind=Kind.PREFIX, precedence=1, pack="p", right_assoc=True)
