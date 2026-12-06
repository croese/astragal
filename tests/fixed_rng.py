"""Test helper: an Rng that returns face indexes you choose, so rolls are exact."""


class FixedRng:
    def __init__(self, *indexes: int) -> None:
        self._indexes = list(indexes)

    def randbelow(self, n: int) -> int:
        index = self._indexes.pop(0)
        assert 0 <= index < n, f"index {index} out of range for a {n}-sided roll"
        return index

    @classmethod
    def faces(cls, *faces: int) -> "FixedRng":
        """For numbered dice: give the faces to show (1-based) instead of indexes."""
        return cls(*(face - 1 for face in faces))
