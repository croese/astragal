import pytest

from astragal import FormulaSyntaxError, Pack, PackConflictError, Precedence, Roller
from astragal.context import RollContext
from astragal.packs import SHIPPED
from astragal.packs.core import core
from astragal.packs.pbta import pbta
from astragal.parser import Parser
from astragal.values import Value


def first(ctx: RollContext, left: Value, right: Value) -> Value:
    return left


def same(ctx: RollContext, operand: Value) -> Value:
    return operand


def same_post(ctx: RollContext, operand: Value, arg: int | None) -> Value:
    return operand


def test_core_is_always_loaded_and_sealed() -> None:
    assert Roller().packs == (core,)
    assert core.sealed


def test_loading_seals_packs() -> None:
    pack = Pack("mine")
    Roller([pack])
    assert pack.sealed


def test_conflict_between_packs_names_both() -> None:
    clash = Pack("clash")
    clash.infix("kh", precedence=Precedence.MODIFIER)(first)
    with pytest.raises(PackConflictError, match=r"'kh'.*pack 'core'.*pack 'clash'"):
        Roller([clash])


def test_prefix_and_infix_from_different_packs_coexist() -> None:
    plus = Pack("plus")
    plus.prefix("+", precedence=Precedence.PREFIX)(same)
    assert str(Roller([plus]).parse("+3+2")) == "(+ (+ 3) 2)"


def test_same_pack_twice() -> None:
    with pytest.raises(PackConflictError, match="'twin' is loaded twice"):
        Roller([Pack("twin"), Pack("twin")])


def test_core_passed_explicitly() -> None:
    with pytest.raises(PackConflictError, match="core is always loaded"):
        Roller([core])


def test_rollers_are_independent() -> None:
    fitd = Pack("fitd")
    fitd.postfix("fitd", precedence=Precedence.OUTCOME)(same_post)
    with_fitd, without = Roller([fitd]), Roller()
    assert str(with_fitd.parse("3d6 fitd")) == "(fitd (d 3 6))"
    with pytest.raises(ValueError, match="unknown operator 'fitd'"):
        without.parse("3d6 fitd")


def test_seeded_rollers_repeat() -> None:
    first_roll = Roller(seed="7").roll("4d6kh3+2d8")
    second_roll = Roller(seed="7").roll("4d6kh3+2d8")
    assert first_roll == second_roll


# Hints about operators in shipped packs that aren't loaded


def parse_error(roller: Roller, formula: str) -> str:
    with pytest.raises(FormulaSyntaxError) as info:
        roller.parse(formula)
    return info.value.message


def test_hint_names_the_unloaded_pack() -> None:
    assert parse_error(Roller(), "3d6 fitd") == (
        "unknown operator 'fitd', which is in the 'fitd' pack (not loaded)"
    )


def test_hint_suggests_close_matches_in_unloaded_packs() -> None:
    # Other close names may follow as more packs ship; the closest comes first.
    assert parse_error(Roller(), "2d6+1 pbat").startswith(
        "unknown operator 'pbat', did you mean 'pbta' (in the 'pbta' pack, not loaded)"
    )


def test_hint_finds_named_dice_in_unloaded_packs() -> None:
    assert parse_error(Roller(), "4dF+1") == (
        "unknown operator 'dF', which is in the 'fate' pack (not loaded)"
    )


def test_hint_still_suggests_loaded_operators() -> None:
    message = parse_error(Roller(), "4d6kj3")
    assert message == "unknown operator 'kj', did you mean 'kl' or 'kh'?"


def test_hint_skips_packs_that_are_loaded() -> None:
    assert parse_error(Roller([pbta]), "2d6 fitd") == (
        "unknown operator 'fitd', which is in the 'fitd' pack (not loaded)"
    )
    assert "pbta" not in Roller([pbta])._unloaded_operators()


def test_hint_is_worked_out_once() -> None:
    roller = Roller()
    assert roller._unloaded is None  # nothing loaded until an error needs it
    first = roller._unloaded_operators()
    assert roller._unloaded_operators() is first
    assert set(first.values()) == set(SHIPPED)  # every shipped pack's operators
    assert first["pbta.adv"] == "pbta"


def test_bare_parser_has_no_pack_hints() -> None:
    parser = Parser(core.operators)
    with pytest.raises(FormulaSyntaxError) as info:
        parser.parse("3d6 fitd")
    assert info.value.message == "unknown operator 'fitd'"
