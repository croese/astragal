import pytest

from astragal.errors import FormulaSyntaxError
from astragal.lexer import Lexer, Token, TokenKind

CORE = ["+", "-", "*", "/", "d", "k", "kh", "kl"]


def texts(formula: str, symbols: list[str] = CORE) -> list[tuple[str, str]]:
    """(kind, text) pairs without the END token, for compact asserts."""
    return [(t.kind.value, t.text) for t in Lexer(symbols).tokenize(formula)[:-1]]


def test_simple_formula() -> None:
    assert texts("3d6+2") == [
        ("number", "3"),
        ("op", "d"),
        ("number", "6"),
        ("op", "+"),
        ("number", "2"),
    ]


def test_longest_match_wins() -> None:
    assert texts("4d6kh3") == [
        ("number", "4"),
        ("op", "d"),
        ("number", "6"),
        ("op", "kh"),
        ("number", "3"),
    ]
    assert texts("4d6k3")[3] == ("op", "k")


def test_longest_match_for_punctuation() -> None:
    assert texts("8d10>=8", ["d", ">", ">="])[3] == ("op", ">=")


def test_letter_symbols_only_match_where_a_word_ends() -> None:
    # `d` is registered and `dF` is not: `dF` is one unknown word, not `d` then `F`.
    assert texts("4dF") == [("number", "4"), ("word", "dF")]
    # A digit, a space or punctuation ends the word, so these still split.
    assert texts("4d6kh3")[1:4] == [("op", "d"), ("number", "6"), ("op", "kh")]
    assert texts("d20 + 1")[0] == ("op", "d")
    assert texts("2d6kh(1)")[3] == ("op", "kh")


@pytest.mark.parametrize(
    ("formula", "word"),
    [
        ("3d6 roll", "roll"),  # not `r` + `oll` or `ro` + `ll`
        ("3d6 fitdd", "fitdd"),  # not `fitd` + `d`
        ("3d6 fitd.resit", "fitd.resit"),  # dots and underscores are part of a word
        ("3d6 my_pack", "my_pack"),
        ("4d6khkl1", "khkl"),  # two letter operators need something between them
    ],
)
def test_typos_are_one_word(formula: str, word: str) -> None:
    symbols = [*CORE, "r", "ro", "fitd"]
    assert ("word", word) in texts(formula, symbols)


def test_symbols_ending_in_punctuation_can_touch_letters() -> None:
    # Only symbols that end in a letter need a word boundary.
    assert texts("2d6!kh", [*CORE, "!"])[3:] == [("op", "!"), ("op", "kh")]


def test_dotted_symbols_match_whole() -> None:
    assert texts("3d6 fitd.resist", [*CORE, "fitd", "fitd.resist"])[-1] == ("op", "fitd.resist")


def test_word_depends_on_loaded_symbols() -> None:
    assert texts("3d6 fitd")[-1] == ("word", "fitd")
    assert texts("3d6 fitd", [*CORE, "fitd"])[-1] == ("op", "fitd")


def test_whitespace_is_skipped_and_positions_kept() -> None:
    tokens = Lexer(CORE).tokenize(" 2 d 6 ")
    assert tokens == [
        Token(TokenKind.NUMBER, "2", 1),
        Token(TokenKind.OP, "d", 3),
        Token(TokenKind.NUMBER, "6", 5),
        Token(TokenKind.END, "", 7),
    ]


def test_parentheses() -> None:
    assert texts("(1+2)d6") == [
        ("(", "("),
        ("number", "1"),
        ("op", "+"),
        ("number", "2"),
        (")", ")"),
        ("op", "d"),
        ("number", "6"),
    ]


def test_empty_formula_is_just_end() -> None:
    assert Lexer(CORE).tokenize("") == [Token(TokenKind.END, "", 0)]


def test_unexpected_character() -> None:
    with pytest.raises(FormulaSyntaxError) as info:
        Lexer(CORE).tokenize("3d6 # 2")
    assert info.value.position == 4
    assert str(info.value) == "unexpected character '#'\n  3d6 # 2\n      ^"


def test_non_ascii_digits_are_not_numbers() -> None:
    with pytest.raises(FormulaSyntaxError, match="unexpected character '²'"):
        Lexer(CORE).tokenize("d6²")
