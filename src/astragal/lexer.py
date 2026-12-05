"""Split a formula string into tokens.

The lexer knows which operator symbols exist (they come from the roller's packs) and
always takes the longest one that matches, so ``4d6kh3`` becomes ``4 d 6 kh 3`` even
though no spaces separate them, and ``kh`` wins over ``k`` if both are registered.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from astragal.errors import FormulaSyntaxError

DIGITS = frozenset("0123456789")  # not str.isdigit(), which accepts '²' and other non-ASCII digits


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
                while end < len(formula) and formula[end].isalpha():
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
                return symbol
        return None
