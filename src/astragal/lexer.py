"""Split a formula string into tokens.

The lexer knows which operator symbols exist (they come from the roller's packs) and
always takes the longest one that matches, so ``4d6kh3`` becomes ``4 d 6 kh 3`` even
though no spaces separate them, and ``kh`` wins over ``k`` if both are registered.

A symbol that ends in a letter only matches where a word ends: ``r`` matches in
``2d6r1`` but not at the start of ``roll``. Otherwise a typo like ``3d6 roll`` would
lex as ``ro`` + ``ll`` and get a baffling error; this way it is one unknown word,
``roll``, and the parser can suggest what was meant.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from astragal.errors import FormulaSyntaxError

DIGITS = frozenset("0123456789")  # not str.isdigit(), which accepts '²' and other non-ASCII digits
WORD_PUNCTUATION = frozenset("._")  # inside words like `fitd.resist` and `two_words`


def _continues_word(char: str) -> bool:
    return char.isalpha() or char in WORD_PUNCTUATION


class TokenKind(StrEnum):
    NUMBER = "number"  # 0-9 run
    OP = "op"  # a registered operator symbol
    WORD = "word"  # a run of letters that matches no registered symbol
    LPAREN = "("
    RPAREN = ")"
    END = "end"  # always the last token; saves the parser from bounds checks


@dataclass(frozen=True)
class Token:
    kind: TokenKind
    text: str
    start: int  # offset into the formula, for error carets


class Lexer:
    """Tokenizes formulas for a fixed set of operator symbols.

    A roller builds one lexer when it's created and reuses it for every roll.
    """

    def __init__(self, symbols: Iterable[str]) -> None:
        # Longest first, so the first match found is the longest one.
        self._symbols = sorted(set(symbols), key=len, reverse=True)

    def tokenize(self, formula: str) -> list[Token]:
        tokens: list[Token] = []
        i = 0
        while i < len(formula):
            char = formula[i]
            if char.isspace():
                i += 1
                continue
            if char in DIGITS:
                end = i
                while end < len(formula) and formula[end] in DIGITS:
                    end += 1
                tokens.append(Token(TokenKind.NUMBER, formula[i:end], i))
                i = end
                continue
            if char == "(":
                tokens.append(Token(TokenKind.LPAREN, char, i))
                i += 1
                continue
            if char == ")":
                tokens.append(Token(TokenKind.RPAREN, char, i))
                i += 1
                continue
            symbol = self._match_symbol(formula, i)
            if symbol is not None:
                tokens.append(Token(TokenKind.OP, symbol, i))
                i += len(symbol)
                continue
            if char.isalpha():
                end = i
                while end < len(formula) and _continues_word(formula[end]):
                    end += 1
                tokens.append(Token(TokenKind.WORD, formula[i:end], i))
                i = end
                continue
            raise FormulaSyntaxError(f"unexpected character {char!r}", formula, i)
        tokens.append(Token(TokenKind.END, "", len(formula)))
        return tokens

    def _match_symbol(self, formula: str, start: int) -> str | None:
        for symbol in self._symbols:
            if formula.startswith(symbol, start):
                end = start + len(symbol)
                # A letter symbol must end a word: `r` doesn't match the start of `roll`.
                if symbol[-1].isalpha() and end < len(formula) and _continues_word(formula[end]):
                    continue
                return symbol
        return None
