import operator

import pytest

from astragal.errors import UnknownCounterError, UnknownOutcomeError
from astragal.result import Result

PLAIN = Result({"total": 13})
POOL = Result({"successes": 3, "ones": 1})


def test_is_a_read_only_mapping() -> None:
    assert PLAIN["total"] == 13
    assert dict(POOL) == {"successes": 3, "ones": 1}
    assert "ones" in POOL
    assert POOL.get("missing", 0) == 0  # .get() still works for optional counters
    with pytest.raises(TypeError):
        POOL["ones"] = 2  # type: ignore[index]


def test_copies_its_input() -> None:
    counters = {"total": 1}
    result = Result(counters)
    counters["total"] = 99
    assert result == 1


def test_unknown_counter_names_what_exists() -> None:
    with pytest.raises(UnknownCounterError) as info:
        POOL["sucesses"]
    assert str(info.value) == "result has no counter 'sucesses' (it has: 'successes', 'ones')"
    assert isinstance(info.value, KeyError)


@pytest.mark.parametrize(
    ("counters", "error"),
    [({"a b": 1}, ValueError), ({"x": 1.5}, TypeError), ({"x": True}, TypeError)],
)
def test_validates_counters(counters: dict[str, object], error: type[Exception]) -> None:
    with pytest.raises(error):
        Result(counters)  # type: ignore[arg-type]


def test_acts_like_an_int_for_reading() -> None:
    assert int(PLAIN) == 13
    assert PLAIN == 13
    assert PLAIN != 12
    assert PLAIN >= 13
    assert PLAIN > 12
    assert PLAIN < 14
    # int on the left: int.__lt__ returns NotImplemented, so Python tries PLAIN.__gt__(10)
    assert 10 < PLAIN  # noqa: SIM300
    assert list(range(20))[PLAIN] == 13  # __index__
    assert f"{PLAIN}" == "13"
    assert f"{PLAIN:>4}" == "  13"


def test_results_compare_by_total() -> None:
    assert Result({"total": 5, "crit": 1}) > Result({"total": 4})
    assert max([Result({"total": 2}), PLAIN, Result({"total": 7})]) is PLAIN


def test_equality_with_mappings_compares_all_counters() -> None:
    assert POOL == {"successes": 3, "ones": 1}
    assert POOL != {"successes": 3}
    assert Result({"total": 13, "crit": 1}) == 13  # with an int, only the total matters


@pytest.mark.parametrize("op", [operator.add, operator.sub, operator.mul])
def test_no_arithmetic(op: object) -> None:
    with pytest.raises(TypeError):
        op(PLAIN, 1)  # type: ignore[operator]


def test_no_total_is_a_clear_error() -> None:
    with pytest.raises(TypeError, match=r"no 'total'.*successes, ones.*result\['successes'\]"):
        int(POOL)
    with pytest.raises(TypeError, match="no 'total'"):
        POOL >= 2  # noqa: B015


def test_truth_value_is_ambiguous() -> None:
    with pytest.raises(TypeError, match="ambiguous"):
        bool(PLAIN)


def test_not_hashable() -> None:
    with pytest.raises(TypeError):
        hash(PLAIN)


def test_display() -> None:
    assert repr(POOL) == "Result({'successes': 3, 'ones': 1})"
    assert str(PLAIN) == "13"
    assert str(POOL) == "successes=3, ones=1"
    assert f"{POOL}" == "successes=3, ones=1"


# Outcomes

TIERED = Result({"total": 9}, outcomes={"pbta.tier": "weak hit", "pbta.advanced": False})


def test_outcomes_are_separate_from_counters() -> None:
    assert TIERED.outcomes["pbta.tier"] == "weak hit"
    assert list(TIERED) == ["total"]  # iterating a result only sees counters
    assert "pbta.tier" not in TIERED
    assert TIERED == 9  # still int-like


def test_no_outcomes_by_default() -> None:
    assert PLAIN.outcomes == {}
    assert len(PLAIN.outcomes) == 0


def test_outcome_values_can_be_str_bool_or_int() -> None:
    result = Result({}, outcomes={"x.label": "partial", "x.crit": True, "x.stress": 2})
    assert dict(result.outcomes) == {"x.label": "partial", "x.crit": True, "x.stress": 2}


@pytest.mark.parametrize(
    ("outcomes", "error"),
    [({"bad name": "x"}, ValueError), ({"x.y": 1.5}, TypeError), ({"x.y": None}, TypeError)],
)
def test_validates_outcomes(outcomes: dict[str, object], error: type[Exception]) -> None:
    with pytest.raises(error):
        Result({}, outcomes=outcomes)  # type: ignore[arg-type]


def test_outcomes_are_read_only_copies() -> None:
    source = {"pbta.tier": "miss"}
    result = Result({"total": 3}, outcomes=source)
    source["pbta.tier"] = "strong hit"
    assert result.outcomes["pbta.tier"] == "miss"
    with pytest.raises(TypeError):
        result.outcomes["pbta.tier"] = "x"  # type: ignore[index]


def test_unknown_outcome_names_what_exists() -> None:
    with pytest.raises(UnknownOutcomeError) as info:
        TIERED.outcomes["pbta.teir"]
    assert str(info.value) == (
        "result has no outcome 'pbta.teir' (it has: 'pbta.tier', 'pbta.advanced')"
    )
    assert isinstance(info.value, KeyError)


def test_a_name_cannot_be_counter_and_outcome() -> None:
    with pytest.raises(ValueError, match="'total' can't be both"):
        Result({"total": 1}, outcomes={"total": "x"})


def test_with_outcomes_adds_to_a_copy() -> None:
    more = TIERED.with_outcomes({"pbta.crit": True})
    assert dict(more.outcomes) == {
        "pbta.tier": "weak hit",
        "pbta.advanced": False,
        "pbta.crit": True,
    }
    assert "pbta.crit" not in TIERED.outcomes
    with pytest.raises(ValueError, match=r"'pbta\.tier' is already set"):
        TIERED.with_outcomes({"pbta.tier": "miss"})


def test_equality_with_outcomes() -> None:
    same = Result({"total": 9}, outcomes={"pbta.tier": "weak hit", "pbta.advanced": False})
    assert same == TIERED
    assert Result({"total": 9}) != TIERED  # result vs result: outcomes count
    assert TIERED == {"total": 9}  # a plain dict describes counters only


def test_display_with_outcomes() -> None:
    assert repr(Result({"total": 9}, outcomes={"pbta.tier": "weak hit"})) == (
        "Result({'total': 9}, outcomes={'pbta.tier': 'weak hit'})"
    )
    assert str(TIERED) == "9 (pbta.tier: weak hit, pbta.advanced: False)"
    assert f"{TIERED:>3}" == "  9"  # a format spec still formats the total
