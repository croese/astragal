import pytest

from astragal import FormulaCheckError, Pack, Roller
from astragal.context import RollContext
from astragal.dice import Die
from astragal.errors import UnknownCounterError
from astragal.result import Result
from astragal.rules import (
    RuleInput,
    first_match,
    parse_range,
    range_table,
    reads,
    rule_requires,
)
from astragal.values import Pool
from fixed_rng import FixedRng

INF = float("inf")


def pool_input(*faces: int, sides: int = 6) -> RuleInput:
    """A RuleInput for a pool of numbered dice showing the given faces."""
    ctx = RollContext(FixedRng.faces(*faces), max_dice=100)
    return RuleInput.from_value(ctx.roll(Die.numbered(sides), len(faces)))


def total(n: int) -> RuleInput:
    return RuleInput({"total": n})


# RuleInput


def test_rule_input_from_a_pool_has_counters_and_dice() -> None:
    roll = pool_input(6, 2, 6)
    assert roll == 14  # int-like, like any Result
    assert roll["total"] == 14
    assert [d.face.value for d in roll.dice] == [6, 2, 6]
    assert roll.kept == roll.dice


def test_rule_input_separates_kept_and_dropped() -> None:
    ctx = RollContext(FixedRng.faces(5, 1), max_dice=10)
    pool = ctx.roll(Die.numbered(6), 2)

    roll = RuleInput.from_value(Pool((pool.dice[0], pool.dice[1].drop("kh"))))
    assert len(roll.dice) == 2
    assert [d.face.value for d in roll.kept] == [5]
    assert repr(roll) == "RuleInput({'total': 5}, dice=[5 (1)])"


def test_rule_input_from_a_result_has_no_dice() -> None:
    roll = RuleInput.from_value(Result({"total": 9}, outcomes={"x.flag": True}))
    assert roll == 9
    assert roll.dice == ()
    assert roll.outcomes["x.flag"] is True  # earlier outcomes are visible to later rules


# parse_range


@pytest.mark.parametrize(
    ("text", "bounds"),
    [
        ("10+", (10, INF)),
        ("..6", (-INF, 6)),
        ("7-9", (7, 9)),
        ("7..9", (7, 9)),
        ("6", (6, 6)),
        ("-1", (-1, -1)),
        ("-2..0", (-2, 0)),
        ("-3--1", (-3, -1)),
        (" 7 - 9 ", (7, 9)),
    ],
)
def test_parse_range(text: str, bounds: tuple[float, float]) -> None:
    assert parse_range(text) == bounds


@pytest.mark.parametrize(
    ("text", "message"),
    [("9-7", "is empty"), ("ten+", "can't read"), ("", "can't read"), ("1-2-3", "can't read")],
)
def test_parse_range_errors(text: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_range(text)


# range_table

PBTA = range_table({"10+": "strong hit", "7-9": "weak hit", "..6": "miss"})


@pytest.mark.parametrize(
    ("value", "tier"),
    [
        (-3, "miss"),
        (6, "miss"),
        (7, "weak hit"),
        (9, "weak hit"),
        (10, "strong hit"),
        (15, "strong hit"),
    ],
)
def test_pbta_table(value: int, tier: str) -> None:
    assert PBTA(total(value)) == tier


def test_fate_ladder_with_negative_numbers() -> None:
    ladder = range_table(
        {"..-2": "terrible", "-1": "poor", "0": "mediocre", "1": "average", "2+": "fair+"}
    )
    assert [ladder(total(n)) for n in (-4, -1, 0, 1, 3)] == [
        "terrible",
        "poor",
        "mediocre",
        "average",
        "fair+",
    ]


def test_table_on_another_counter() -> None:
    hits = range_table({"0": "fail", "1-2": "partial", "3+": "full"}, counter="successes")
    assert hits(RuleInput({"successes": 2})) == "partial"
    assert hits.requires == {"successes"}


def test_gaps_match_nothing() -> None:
    only_high = range_table({"10+": "strong hit"})
    assert only_high(total(10)) == "strong hit"
    assert only_high(total(4)) is None


def test_overlapping_ranges_are_rejected() -> None:
    with pytest.raises(ValueError, match="'weak hit' and 'strong hit' overlap"):
        range_table({"7-10": "weak hit", "10+": "strong hit"})


def test_empty_table_is_rejected() -> None:
    with pytest.raises(ValueError, match="at least one range"):
        range_table({})


def test_missing_counter_is_an_error_not_a_miss() -> None:
    with pytest.raises(UnknownCounterError):
        PBTA(RuleInput({"successes": 3}))


def test_table_values_can_be_any_outcome_value() -> None:
    hit = range_table({"..0": False, "1+": True}, counter="successes")
    assert hit(RuleInput({"successes": 0})) is False  # False is an answer, not "no match"


def test_table_repr_and_requires() -> None:
    assert repr(PBTA) == "range_table({'10+': 'strong hit', '7-9': 'weak hit', '..6': 'miss'})"
    assert PBTA.requires == {"total"}


# first_match, with pool-aware rules from the design doc


def fitd_crit(roll: RuleInput) -> str | None:
    """FitD: two or more 6s is a critical."""
    return "critical" if sum(d.face.value == 6 for d in roll.kept) >= 2 else None


def sr_glitch(roll: RuleInput) -> bool:
    """Shadowrun: a glitch when more than half the pool shows 1."""
    return sum(d.face.value == 1 for d in roll.kept) > len(roll.kept) / 2


FITD_HIGHEST = range_table(
    {"6": "full", "4-5": "partial", "..3": "failure"}, counter="fitd.highest"
)


def fitd_input(*faces: int) -> RuleInput:
    roll = pool_input(*faces)
    return RuleInput({"fitd.highest": max(faces)}, dice=roll.dice)


def test_first_match_tries_rules_in_order() -> None:
    tier = first_match(fitd_crit, FITD_HIGHEST)
    assert tier(fitd_input(6, 6, 2)) == "critical"
    assert tier(fitd_input(6, 3, 2)) == "full"
    assert tier(fitd_input(5, 1)) == "partial"
    assert tier(fitd_input(1, 2, 3)) == "failure"


def test_first_match_returns_none_when_nothing_applies() -> None:
    assert first_match(lambda roll: None)(total(1)) is None


def test_first_match_does_not_skip_false() -> None:
    assert first_match(sr_glitch, lambda roll: True)(pool_input(1, 4, 5)) is False


def test_pool_aware_rule() -> None:
    assert sr_glitch(pool_input(1, 1, 3)) is True
    assert sr_glitch(pool_input(1, 1, 3, 4)) is False  # exactly half isn't more than half


def test_first_match_requires() -> None:
    combined = first_match(PBTA, range_table({"1+": "x"}, counter="successes"))
    assert combined.requires == frozenset({"total", "successes"})
    assert first_match(fitd_crit, PBTA).requires is None  # fitd_crit doesn't declare
    assert rule_requires(PBTA) == frozenset({"total"})
    assert rule_requires(fitd_crit) is None


def test_first_match_needs_a_rule() -> None:
    with pytest.raises(ValueError, match="at least one rule"):
        first_match()


# reads: declaring what a rule function reads


@reads("total")
def high(roll: RuleInput) -> bool:
    return roll["total"] >= 10


@reads()
def doubles(roll: RuleInput) -> bool:
    values = [d.face.value for d in roll.kept]
    return len(values) != len(set(values))


def test_reads_declares_and_still_calls() -> None:
    assert rule_requires(high) == frozenset({"total"})
    assert rule_requires(doubles) == frozenset()  # reads only the dice
    assert high(RuleInput({"total": 12})) is True
    assert doubles(pool_input(3, 3)) is True


def test_reads_repr_names_the_function() -> None:
    assert repr(high) == "reads('total')(high)"
    assert repr(doubles) == "reads()(doubles)"


def test_reads_rejects_bad_names() -> None:
    with pytest.raises(ValueError, match="reads: invalid value name 'bad name'"):
        reads("bad name")


def test_reads_combines_with_first_match() -> None:
    assert rule_requires(first_match(doubles, high)) == frozenset({"total"})


def test_a_keyword_with_declared_rules_is_checked_when_parsing() -> None:
    pack = Pack("declared")
    pack.outcome("hi", rules={"declared.high": high, "declared.doubles": doubles})
    (keyword,) = pack.operators
    assert keyword.requires == frozenset({"total"})
    with pytest.raises(FormulaCheckError, match="'hi' needs 'total'"):
        Roller([pack]).parse("4d6>=3 hi")
    assert Roller([pack]).parse("2d6 hi")


def test_an_undeclared_rule_leaves_the_keyword_unchecked() -> None:
    pack = Pack("undeclared")
    pack.outcome("hi", rules={"undeclared.high": lambda roll: roll["total"] >= 10})
    (keyword,) = pack.operators
    assert keyword.requires is None
