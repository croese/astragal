"""The version-stable generator.

The known-answer tests below pin sha256-ctr/1's output. If one fails, the algorithm has
changed and every saved record would stop verifying: don't update the numbers, give the
new algorithm a new name (see rng.py).
"""

import hashlib
from collections import Counter

import pytest

from astragal.rng import GENERATORS, SHA256_CTR_1, HashRng, accept, generator, new_seed

# Known answers


@pytest.mark.parametrize(
    ("seed", "d6s"),
    [
        ("astragal", [5, 4, 1, 3, 6, 5, 5, 1, 3, 4]),
        ("test-seed", [5, 1, 4, 3, 1, 1, 2, 2, 1, 3]),
        ("🎲 unicode", [3, 5, 5, 4, 2, 1, 5, 6, 3, 1]),  # any text works: UTF-8 encoded
    ],
)
def test_known_d6_rolls(seed: str, d6s: list[int]) -> None:
    rng = HashRng(seed)
    assert [rng.randbelow(6) + 1 for _ in range(10)] == d6s


@pytest.mark.parametrize(("seed", "d20"), [("astragal", 7), ("test-seed", 11), ("🎲 unicode", 19)])
def test_known_d20_rolls(seed: str, d20: int) -> None:
    assert HashRng(seed).randbelow(20) + 1 == d20


def test_known_first_draw() -> None:
    assert HashRng("astragal").draw() == int(
        "ad1bfab250f4a95c6589560e98d05bb30cfb57310f5c30107dd4c12e4c2f1bd6", 16
    )


def test_draw_matches_the_written_specification() -> None:
    # Rebuild draw 0 and draw 1 by hand from the spec in rng.py, independently of it.
    seed = "🎲 unicode".encode()
    for counter in (0, 1):
        message = (
            b"astragal/sha256-ctr/1\x00"
            + len(seed).to_bytes(8, "big")
            + seed
            + counter.to_bytes(8, "big")
        )
        expected = int.from_bytes(hashlib.sha256(message).digest(), "big")
        rng = HashRng("🎲 unicode")
        for _ in range(counter):
            rng.draw()
        assert rng.draw() == expected


# Behaviour


def test_same_seed_same_rolls_different_seed_different_rolls() -> None:
    def rolls(seed: str) -> list[int]:
        rng = HashRng(seed)
        return [rng.randbelow(100) for _ in range(20)]

    assert rolls("a") == rolls("a")
    assert rolls("a") != rolls("b")


def test_one_sided_die_uses_no_draw() -> None:
    rng = HashRng("x")
    assert rng.randbelow(1) == 0
    assert rng.draws == 0


def test_each_roll_uses_one_draw() -> None:
    rng = HashRng("x")
    for _ in range(5):
        rng.randbelow(6)
    assert rng.draws == 5


def test_faces_are_roughly_even() -> None:
    # Deterministic (fixed seed), so not flaky: 6000 d6 rolls, each face near 1000.
    rng = HashRng("distribution")
    counts = Counter(rng.randbelow(6) for _ in range(6000))
    assert set(counts) == set(range(6))
    assert all(900 < count < 1100 for count in counts.values()), counts


def test_huge_dice_work() -> None:
    assert 0 <= HashRng("x").randbelow(10**15) < 10**15


@pytest.mark.parametrize("n", [0, -1])
def test_randbelow_needs_a_positive_n(n: int) -> None:
    with pytest.raises(ValueError, match="n >= 1"):
        HashRng("x").randbelow(n)


@pytest.mark.parametrize("seed", ["", None, 42, b"bytes"])
def test_seed_must_be_non_empty_text(seed: object) -> None:
    with pytest.raises(ValueError, match="non-empty string"):
        HashRng(seed)  # type: ignore[arg-type]


# Rejection sampling


def test_accept_rejects_the_uneven_top() -> None:
    # With 10 possible values and n=3, 0-8 split evenly (three each); 9 must be redrawn.
    assert [accept(x, 3, space=10) for x in range(10)] == [0, 1, 2, 0, 1, 2, 0, 1, 2, None]


def test_randbelow_redraws_after_a_rejection() -> None:
    class Scripted(HashRng):
        def __init__(self, values: list[int]) -> None:
            super().__init__("scripted")
            self.values = values

        def draw(self) -> int:
            self.draws += 1
            return self.values.pop(0)

    # 2**256 % 3 == 1, so the very largest value is the one rejected for n=3.
    rng = Scripted([2**256 - 1, 5])
    assert rng.randbelow(3) == 2
    assert rng.draws == 2


# Seeds and names


def test_new_seed_is_32_hex_characters_and_unique() -> None:
    seeds = {new_seed() for _ in range(100)}
    assert len(seeds) == 100
    assert all(len(s) == 32 and int(s, 16) >= 0 for s in seeds)


def test_generator_by_name() -> None:
    rng = generator(SHA256_CTR_1, "astragal")
    assert isinstance(rng, HashRng)
    assert rng.randbelow(20) + 1 == 7
    assert HashRng.name == SHA256_CTR_1
    assert list(GENERATORS) == ["sha256-ctr/1"]


def test_unknown_generator_name() -> None:
    with pytest.raises(
        ValueError, match=r"unknown generator 'md5/9' \(this version knows: sha256-ctr/1\)"
    ):
        generator("md5/9", "x")
