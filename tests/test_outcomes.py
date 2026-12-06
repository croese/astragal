"""Outcome operators: the two ways a pack attaches outcomes to a roll.

1. `pack.outcome(...)`: a keyword plus named rules. Enough for most systems: see the
   shipped PbtA pack (src/astragal/packs/pbta.py), and the `dice` demo pack below.
2. A normal `@pack.postfix` operator that returns a Result with outcomes, for systems
   that roll or aggregate differently while reading the dice: see the shipped FitD pack
   (src/astragal/packs/fitd.py).
"""

import re

import pytest

from astragal import (
    FormulaCheckError,
    FormulaSyntaxError,
    Pack,
    Precedence,
    Result,
    Roller,
    RollError,
)
from astragal.context import RollContext
from astragal.packs import fitd, pbta
from astragal.rules import RuleInput, range_table
from astragal.values import Value
from fixed_rng import FixedRng

# 1b. Several rules in order; later rules see earlier outcomes; one is optional.


def doubles(roll: RuleInput) -> bool:
    faces = [d.face.value for d in roll.kept]
    return len(faces) != len(set(faces))


def boxcars(roll: RuleInput) -> bool | None:
    """Only applies to doubles: reads the outcome the previous rule set."""
    if not roll.outcomes["dice.doubles"]:
        return None
    return roll == 12


dice = Pack("dice")
dice.outcome(
    "check",
    rules={
        "dice.doubles": doubles,
        "dice.boxcars": boxcars,
        "dice.tier": range_table({"8+": "pass", "..7": "fail"}),
    },
    optional={"dice.boxcars"},
)
dice.seal()


def roller(*faces: int) -> Roller:
    return Roller([pbta, dice, fitd], rng=FixedRng.faces(*faces))


# pbta


@pytest.mark.parametrize(
    ("faces", "total", "tier"),
    [((5, 5), 11, "strong hit"), ((3, 5), 9, "weak hit"), ((1, 2), 4, "miss")],
)
def test_pbta(faces: tuple[int, int], total: int, tier: str) -> None:
    result = roller(*faces).roll("2d6+1 pbta")
    assert result == total  # counters pass through
    assert result.outcomes["pbta.tier"] == tier


@pytest.mark.parametrize(
    ("faces", "bonus", "tier"),
    [
        ((6, 6), 0, "critical"),
        ((5, 5), 2, "critical"),  # 12 with the stat counts
        ((5, 5), 1, "strong hit"),
        ((4, 5), 1, "strong hit"),
        ((3, 5), 1, "weak hit"),
        ((1, 2), 1, "miss"),
    ],
)
def test_pbta_advanced(faces: tuple[int, int], bonus: int, tier: str) -> None:
    result = roller(*faces).roll(f"2d6+{bonus} pbta.adv")
    assert result == sum(faces) + bonus
    assert dict(result.outcomes) == {"pbta.tier": tier}


def test_pbta_and_pbta_adv_both_set_the_tier() -> None:
    with pytest.raises(FormulaCheckError, match=r"'pbta\.tier' is already set \(by 'pbta'\)"):
        Roller([pbta]).parse("2d6 pbta pbta.adv")


def test_dotted_keywords_are_whole_words() -> None:
    assert str(Roller([pbta]).parse("2d6 pbta.adv")) == "(pbta.adv (d 2 6))"
    with pytest.raises(FormulaSyntaxError, match=r"did you mean 'pbta\.adv'"):
        Roller([pbta]).parse("2d6 pbta.ad")


def test_outcome_keyword_reads_the_whole_formula() -> None:
    assert str(Roller([pbta]).parse("2d6+1 pbta")) == "(pbta (+ (d 2 6) 1))"


def test_outcomes_show_in_str() -> None:
    assert str(roller(3, 5).roll("2d6+1 pbta")) == "9 (pbta.tier: weak hit)"


# several rules


def test_rules_run_in_order_and_see_earlier_outcomes() -> None:
    result = roller(6, 6).roll("2d6 check")
    assert dict(result.outcomes) == {
        "dice.doubles": True,
        "dice.boxcars": True,
        "dice.tier": "pass",
    }


def test_optional_outcome_left_unset() -> None:
    result = roller(2, 5).roll("2d6 check")
    assert dict(result.outcomes) == {"dice.doubles": False, "dice.tier": "fail"}


def test_rules_see_no_dice_after_arithmetic() -> None:
    # `+` turned the dice into a number, so `doubles` sees an empty pool.
    assert roller(4, 4).roll("2d6+0 check").outcomes["dice.doubles"] is False


def test_required_outcome_missing_is_an_error() -> None:
    gappy = Pack("gappy")
    gappy.outcome("hi", rules={"gappy.tier": range_table({"10+": "high"})})
    with pytest.raises(RollError, match=r"'hi': range_table\(.*\) gave no 'gappy.tier'"):
        Roller([gappy], rng=FixedRng.faces(1, 1)).roll("2d6 hi")


def test_rule_reading_a_missing_counter_is_a_roll_error() -> None:
    # The lambda doesn't declare what it reads, so the keyword can't be checked when
    # parsing; rolling it on dice without a total must still be a RollError, not a crash.
    loose = Pack("loose_rule")
    loose.outcome("hi", rules={"loose_rule.high": lambda roll: roll["total"] >= 10})
    with pytest.raises(RollError, match="'hi' can't read this roll: result has no counter 'total'"):
        Roller([loose], rng=FixedRng.faces(5)).roll("1d6>=3 hi")


def test_same_outcome_twice_is_caught_when_parsing() -> None:
    with pytest.raises(FormulaCheckError, match=r"'pbta\.tier' is already set \(by 'pbta'\)"):
        Roller([pbta]).parse("2d6 pbta pbta")


def test_arithmetic_after_an_outcome_is_caught_when_parsing() -> None:
    with pytest.raises(FormulaCheckError, match=r"'\+' would discard the outcome 'pbta\.tier'"):
        Roller([pbta]).parse("(2d6 pbta)+1")


def test_fitd_plus_two_is_caught_when_parsing() -> None:
    # The design doc's example of misuse.
    with pytest.raises(
        FormulaCheckError,
        match=r"'\+' would discard the outcomes 'fitd\.critical' and 'fitd\.tier'",
    ):
        Roller([fitd]).parse("3d6 fitd + 2")


def test_roll_time_guards_remain_for_undeclared_operators() -> None:
    # `same` declares nothing, so the checker can't see through it; core's guard can.
    loose = Pack("loose")

    @loose.postfix("same", precedence=Precedence.MODIFIER)
    def same(ctx: RollContext, operand: Value, arg: int | None) -> Value:
        return operand

    rolling = Roller([pbta, loose], rng=FixedRng.faces(3, 5))
    rolling.parse("(2d6 pbta)same+1")  # parses: the shape after `same` is unknown
    with pytest.raises(RollError, match=r"'\+' would discard the outcome 'pbta\.tier'"):
        rolling.roll("(2d6 pbta)same+1")


def test_generated_function_is_returned_and_callable() -> None:
    pack = Pack("p")
    apply = pack.outcome("t", rules={"p.big": lambda roll: roll > 5})
    (op,) = pack.operators
    assert pack.postfix_impls[op] is apply
    ctx = RollContext(FixedRng(), max_dice=1)
    assert apply(ctx, Result({"total": 9}), None) == Result({"total": 9}, outcomes={"p.big": True})


# declaration errors


@pytest.mark.parametrize("name", ["tier", "other.tier", "pbta", "pbta.", "pbta.bad name"])
def test_outcome_names_must_be_in_the_pack_namespace(name: str) -> None:
    with pytest.raises(ValueError, match=r"must look like 'mine\.something'"):
        Pack("mine").outcome("k", rules={name: lambda roll: 1})


def test_outcome_needs_rules() -> None:
    with pytest.raises(ValueError, match="at least one rule"):
        Pack("mine").outcome("k", rules={})


def test_optional_names_must_have_rules() -> None:
    with pytest.raises(ValueError, match=r"\['mine.typo'\] have no rule"):
        Pack("mine").outcome("k", rules={"mine.x": lambda roll: 1}, optional={"mine.typo"})


def test_rules_mapping_is_copied() -> None:
    rules = {"mine.x": lambda roll: 1}
    pack = Pack("mine")
    apply = pack.outcome("k", rules=rules)
    rules["mine.y"] = lambda roll: 2
    ctx = RollContext(FixedRng(), max_dice=1)
    assert dict(as_outcomes(apply(ctx, Result({"total": 0}), None))) == {"mine.x": 1}


def as_outcomes(value: Value) -> dict[str, object]:
    assert isinstance(value, Result)
    return dict(value.outcomes)


# FitD


@pytest.mark.parametrize(
    ("formula", "faces", "total", "tier", "crit"),
    [
        ("3d6 fitd", (2, 5, 4), 5, "partial success", False),
        ("3d6 fitd", (6, 1, 3), 6, "full success", False),
        ("3d6 fitd", (6, 6, 1), 6, "critical", True),
        ("1d6 fitd", (3,), 3, "failure", False),
        ("0d6 fitd", (6, 6), 6, "full success", False),  # zero dice: no crit possible
        ("0d6 fitd", (2, 6), 2, "failure", False),  # zero dice: lowest of 2d6
        ("4d6kl2 fitd", (6, 6, 1, 2), 2, "failure", False),  # the dropped 6s don't count
        ("3d6kh2 fitd", (1, 6, 6), 6, "critical", True),
        ("2d6kl0 fitd", (6, 6, 3, 1), 1, "failure", False),  # nothing kept: zero-dice rule
    ],
)
def test_fitd(formula: str, faces: tuple[int, ...], total: int, tier: str, crit: bool) -> None:
    result = roller(*faces).roll(formula)
    assert result == total
    assert dict(result.outcomes) == {"fitd.tier": tier, "fitd.critical": crit}


def test_fitd_record_shows_which_die_counted() -> None:
    record = roller(2, 5, 4).roll_record("3d6 fitd")
    assert [(d.face, d.kept) for d in record.dice] == [
        ("2", False),
        ("5", True),
        ("4", False),
    ]


def test_fitd_zero_dice_record_has_the_extra_dice() -> None:
    record = roller(2, 6).roll_record("0d6 fitd")
    assert [(d.face, d.kept) for d in record.dice] == [("2", True), ("6", False)]


def test_fitd_needs_d6s() -> None:
    with pytest.raises(RollError, match="'fitd' reads d6s"):
        roller(1, 2).roll("2d8 fitd")


def test_fitd_needs_dice() -> None:
    with pytest.raises(FormulaCheckError, match="'fitd' needs dice, but its operand is a number"):
        Roller([fitd]).parse("3 fitd")


def test_fitd_reads_a_joined_pool() -> None:
    # An assist die joins the pool: 2d6 from the action rating plus 1d6.
    result = roller(2, 3, 6).roll("(2d6+1d6) fitd")
    assert result == 6
    assert result.outcomes["fitd.tier"] == "full success"


# FitD resistance rolls


@pytest.mark.parametrize(
    ("formula", "faces", "total", "stress", "crit"),
    [
        ("3d6 fitd.resist", (2, 5, 4), 5, 1, False),
        ("3d6 fitd.resist", (6, 1, 3), 6, 0, False),
        ("3d6 fitd.resist", (6, 6, 1), 6, -1, True),  # a critical clears 1 stress
        ("1d6 fitd.resist", (1,), 1, 5, False),
        ("0d6 fitd.resist", (6, 6), 6, 0, False),  # zero dice: no crit possible
        ("0d6 fitd.resist", (2, 6), 2, 4, False),  # zero dice: lowest of 2d6
        ("4d6kl2 fitd.resist", (6, 6, 1, 2), 2, 4, False),  # the dropped 6s don't count
        ("3d6kh2 fitd.resist", (1, 6, 6), 6, -1, True),
        ("2d6kl0 fitd.resist", (6, 6, 3, 1), 1, 5, False),  # nothing kept: zero-dice rule
    ],
)
def test_fitd_resist(
    formula: str, faces: tuple[int, ...], total: int, stress: int, crit: bool
) -> None:
    result = roller(*faces).roll(formula)
    assert result == {"total": total, "fitd.stress": stress}
    assert dict(result.outcomes) == {"fitd.critical": crit}


def test_fitd_resist_record_shows_which_die_counted() -> None:
    record = roller(2, 5, 4).roll_record("3d6 fitd.resist")
    assert [(d.face, d.dropped_by) for d in record.dice] == [
        ("2", "fitd.resist"),
        ("5", None),
        ("4", "fitd.resist"),
    ]


@pytest.mark.parametrize(
    ("formula", "message"),
    [
        ("3d6 fitd.resist + 1", r"'\+' would discard the outcome 'fitd\.critical'"),
        (
            "3d6 fitd fitd.resist",
            r"'fitd\.resist' needs dice, but its operand \(from 'fitd'\) isn't dice any more",
        ),
        ("3 fitd.resist", r"'fitd\.resist' needs dice, but its operand is a number"),
    ],
)
def test_fitd_resist_mistakes_are_caught_when_parsing(formula: str, message: str) -> None:
    with pytest.raises(FormulaCheckError, match=message):
        Roller([fitd]).parse(formula)


@pytest.mark.parametrize(
    ("formula", "message"),
    [
        ("2d8 fitd.resist", "'fitd.resist' reads d6s, like '3d6 fitd.resist'"),
    ],
)
def test_fitd_resist_roll_errors(formula: str, message: str) -> None:
    with pytest.raises(RollError, match=re.escape(message)):
        roller(1, 2).roll(formula)


# Every outcome keyword reads only the dice kh and kl kept


@pytest.mark.parametrize(
    ("formula", "faces", "total", "outcomes"),
    [
        ("3d6kh2+1 pbta", (1, 5, 6), 12, {"pbta.tier": "strong hit"}),
        ("3d6kl2+1 pbta", (6, 1, 2), 4, {"pbta.tier": "miss"}),
        ("3d6kh2+1 pbta.adv", (1, 5, 6), 12, {"pbta.tier": "critical"}),
        ("3d6kl2+1 pbta.adv", (6, 5, 5), 11, {"pbta.tier": "strong hit"}),
        ("3d6kh2 fitd", (6, 1, 4), 6, {"fitd.tier": "full success", "fitd.critical": False}),
        ("3d6kl1 fitd", (6, 6, 4), 4, {"fitd.tier": "partial success", "fitd.critical": False}),
        ("3d6kh1 fitd.resist", (6, 6, 4), 6, {"fitd.critical": False}),  # one 6 kept: no crit
        ("3d6kl2 fitd.resist", (6, 3, 4), 4, {"fitd.critical": False}),
        (
            "3d6kh2 check",
            (1, 4, 4),
            8,
            {"dice.doubles": True, "dice.boxcars": False, "dice.tier": "pass"},
        ),
        (
            "3d6kl2 check",
            (4, 6, 4),
            8,
            {"dice.doubles": True, "dice.boxcars": False, "dice.tier": "pass"},
        ),
    ],
)
def test_outcome_keywords_after_keeping(
    formula: str, faces: tuple[int, ...], total: int, outcomes: dict[str, object]
) -> None:
    result = roller(*faces).roll(formula)
    assert result["total"] == total
    assert dict(result.outcomes) == outcomes
