import operator

import pytest

from astragal.errors import UnknownCounterError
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
