from collections.abc import Callable

import pytest

from astragal.context import RollContext
from astragal.operators import Arg, Kind, Operator, Precedence
from astragal.pack import Pack
from astragal.values import Value


def first(ctx: RollContext, left: Value, right: Value) -> Value:
    return left


def same(ctx: RollContext, operand: Value) -> Value:
    return operand


def same_post(ctx: RollContext, operand: Value, arg: int | None) -> Value:
    return operand


def test_decorator_returns_function_unchanged() -> None:
    pack = Pack("test")
    decorated = pack.infix("+", precedence=Precedence.SUM)(first)
    assert decorated is first
    # Checked by mypy, not at runtime: if the decorator lost the signature, `decorated`
    # would be a bare InfixImpl and this assignment would be a type error.
    typed: Callable[[RollContext, Value, Value], Value] = decorated
    assert typed is first


def test_registers_each_kind() -> None:
    pack = Pack("test")
    pack.prefix("-", precedence=Precedence.PREFIX)(same)
    pack.infix("^", precedence=35, right_assoc=True)(first)
    pack.postfix("kh", precedence=Precedence.MODIFIER, arg=Arg.OPTIONAL)(same_post)

    neg, power, keep = pack.operators
    assert neg == Operator(symbol="-", kind=Kind.PREFIX, precedence=40, pack="test")
    assert power.kind is Kind.INFIX and power.right_assoc
    assert keep.kind is Kind.POSTFIX and keep.arg is Arg.OPTIONAL
    assert pack.prefix_impls[neg] is same
    assert pack.infix_impls[power] is first
    assert pack.postfix_impls[keep] is same_post


def test_impl_tables_are_read_only() -> None:
    pack = Pack("test")
    with pytest.raises(TypeError):
        pack.infix_impls[Operator(symbol="x", kind=Kind.INFIX, precedence=1, pack="test")] = first  # type: ignore[index]


def test_operators_keep_registration_order() -> None:
    pack = Pack("test")
    for symbol in ["b", "a", "c"]:
        pack.infix(symbol, precedence=1)(first)
    assert [op.symbol for op in pack.operators] == ["b", "a", "c"]


def test_same_symbol_prefix_and_infix_is_allowed() -> None:
    pack = Pack("test")
    pack.prefix("-", precedence=Precedence.PREFIX)(same)
    pack.infix("-", precedence=Precedence.SUM)(first)
    assert len(pack.operators) == 2


def test_same_symbol_after_operand_conflicts() -> None:
    pack = Pack("test")
    pack.infix("!", precedence=1)(first)
    with pytest.raises(ValueError, match="already has infix operator '!'"):
        pack.postfix("!", precedence=1)(same_post)
    with pytest.raises(ValueError, match="already has infix operator '!'"):
        pack.infix("!", precedence=1)(first)
    assert len(pack.operators) == 1


def test_bad_declaration_fails_before_decorating() -> None:
    pack = Pack("test")
    with pytest.raises(ValueError, match="at least 1"):
        pack.infix("x", precedence=0)
    assert pack.operators == ()


def test_packs_do_not_share_registries() -> None:
    one, two = Pack("one"), Pack("two")
    one.infix("+", precedence=1)(first)
    two.infix("+", precedence=1)(first)  # no conflict
    assert [op.pack for op in one.operators] == ["one"]
    assert [op.pack for op in two.operators] == ["two"]


def test_sealed_pack_refuses_registration() -> None:
    pack = Pack("test")
    assert not pack.sealed
    pack.seal()
    assert pack.sealed
    with pytest.raises(RuntimeError, match="sealed"):
        pack.infix("+", precedence=1)(first)
    assert pack.operators == ()


@pytest.mark.parametrize("name", ["", "my-pack", "1pack", "sr.extra"])
def test_pack_name_must_be_identifier(name: str) -> None:
    with pytest.raises(ValueError, match="identifier"):
        Pack(name)
