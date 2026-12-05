from collections.abc import Callable

import pytest

from astragal.operators import Arg, Kind, Operator, Precedence
from astragal.pack import Pack


def test_decorator_returns_function_unchanged() -> None:
    pack = Pack("test")

    def add(left: int, right: int) -> int:
        return left + right

    decorated = pack.operator("+", kind=Kind.INFIX, precedence=Precedence.SUM)(add)

    assert decorated is add
    # Checked by mypy, not at runtime: if the decorator lost the signature, `decorated`
    # would be Callable[..., object] and this assignment would be a type error.
    typed: Callable[[int, int], int] = decorated
    assert typed(2, 3) == 5


def test_registers_operator_with_pack_name() -> None:
    pack = Pack("test")

    @pack.operator("kh", kind=Kind.POSTFIX, precedence=Precedence.MODIFIER, arg=Arg.OPTIONAL)
    def keep_highest() -> None: ...

    assert pack.operators == (
        Operator(
            symbol="kh",
            kind=Kind.POSTFIX,
            precedence=Precedence.MODIFIER,
            pack="test",
            arg=Arg.OPTIONAL,
        ),
    )
    assert pack.implementation(pack.operators[0]) is keep_highest


def test_operators_keep_registration_order() -> None:
    pack = Pack("test")
    for symbol in ["b", "a", "c"]:
        pack.operator(symbol, kind=Kind.INFIX, precedence=1)(lambda: None)
    assert [op.symbol for op in pack.operators] == ["b", "a", "c"]


def test_same_symbol_prefix_and_infix_is_allowed() -> None:
    pack = Pack("test")
    pack.operator("-", kind=Kind.PREFIX, precedence=Precedence.PREFIX)(lambda: None)
    pack.operator("-", kind=Kind.INFIX, precedence=Precedence.SUM)(lambda: None)
    assert len(pack.operators) == 2


@pytest.mark.parametrize("second", [Kind.INFIX, Kind.POSTFIX])
def test_same_symbol_after_operand_conflicts(second: Kind) -> None:
    pack = Pack("test")
    pack.operator("!", kind=Kind.INFIX, precedence=1)(lambda: None)
    with pytest.raises(ValueError, match="already has infix operator '!'"):
        pack.operator("!", kind=second, precedence=1)(lambda: None)
    assert len(pack.operators) == 1


def test_bad_declaration_fails_before_decorating() -> None:
    pack = Pack("test")
    with pytest.raises(ValueError, match="only postfix"):
        pack.operator("x", kind=Kind.INFIX, precedence=1, arg=Arg.OPTIONAL)
    assert pack.operators == ()


def test_packs_do_not_share_registries() -> None:
    first, second = Pack("first"), Pack("second")
    first.operator("+", kind=Kind.INFIX, precedence=1)(lambda: None)
    second.operator("+", kind=Kind.INFIX, precedence=1)(lambda: None)  # no conflict
    assert [op.pack for op in first.operators] == ["first"]
    assert [op.pack for op in second.operators] == ["second"]


def test_sealed_pack_refuses_registration() -> None:
    pack = Pack("test")
    assert not pack.sealed
    pack.seal()
    assert pack.sealed
    with pytest.raises(RuntimeError, match="sealed"):
        pack.operator("+", kind=Kind.INFIX, precedence=1)(lambda: None)
    assert pack.operators == ()


@pytest.mark.parametrize("name", ["", "my-pack", "1pack", "sr.extra"])
def test_pack_name_must_be_identifier(name: str) -> None:
    with pytest.raises(ValueError, match="identifier"):
        Pack(name)
