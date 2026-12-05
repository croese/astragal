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


def test_symbol_can_prefix_a_word() -> None:
    # `d` is registered, `F` is not: they split. (Fate's dF is a step 2 concern.)
    assert texts("4dF") == [("number", "4"), ("op", "d"), ("word", "F")]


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
