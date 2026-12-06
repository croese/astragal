"""A Pratt parser whose operators come from packs.

How Pratt parsing works, in short: `_expression(min_bp)` reads one operand, then keeps
absorbing operators that bind *tighter* than `min_bp`. When an infix operator is
absorbed, its right side is parsed with `min_bp` set to that operator's precedence, so
looser operators wait for the outer loop. For `1 + 2 * 3`:

    _expression(0): operand 1; `+` (20) > 0, so parse its right side with _expression(20)
      _expression(20): operand 2; `*` (30) > 20, so parse its right side: 3
      -> (* 2 3)
    -> (+ 1 (* 2 3))

All grammar knowledge lives in two tables built from the operators' declarations, so
adding syntax is adding table entries.
"""

import difflib
from collections.abc import Callable, Iterable, Mapping

from astragal.errors import FormulaSyntaxError, PackConflictError
from astragal.lexer import Lexer, Token, TokenKind
from astragal.operators import Arg, Kind, Operator
from astragal.tree import Expr, Infix, Number, Postfix, Prefix, Term

# Formulas can come from untrusted users, so bound what one can make the parser do.
MAX_NUMBER_DIGITS = 15  # below 2**53, so values survive JSON and JavaScript unchanged
MAX_DEPTH = 100  # nesting of parentheses and prefix operators; stops RecursionError
# Chains like `1+1+1+...` build a deep tree without nesting, and the evaluator, str() and
# == all recurse through it. Capping the length caps that depth too (at about 250).
MAX_FORMULA_LENGTH = 500


class Parser:
    """Parses formulas using a fixed set of operators. Reusable and safe to share."""

    def __init__(
        self,
        operators: Iterable[Operator],
        *,
        unloaded: Callable[[], Mapping[str, str]] | None = None,
    ) -> None:
        """`unloaded`, if given, returns {symbol: pack name} for operators in packs that
        exist but aren't loaded. It's only called to improve an error message."""
        self._unloaded = unloaded
        # Operators that start an expression (prefix, term) and those that follow one
        # (infix, postfix) live in separate tables, so `-` can be in both.
        self.starts: dict[str, Operator] = {}
        self.follows: dict[str, Operator] = {}
        for op in operators:
            table = self.follows if op.follows_operand else self.starts
            existing = table.get(op.symbol)
            if existing is not None:
                raise PackConflictError(
                    f"operator {op.symbol!r} is defined twice: as {existing.kind} in pack "
                    f"{existing.pack!r} and as {op.kind} in pack {op.pack!r}"
                )
            table[op.symbol] = op
        self.symbols = sorted(self.starts.keys() | self.follows.keys())
        self._lexer = Lexer(self.symbols)

    def parse(self, formula: str) -> Expr:
        if len(formula) > MAX_FORMULA_LENGTH:
            raise FormulaSyntaxError(
                f"formula is too long (at most {MAX_FORMULA_LENGTH} characters)",
                formula,
                MAX_FORMULA_LENGTH,
            )
        return _Parse(self, formula).run()


class _Parse:
    """The state of parsing one formula. A new one is made per call, so the Parser
    itself holds no per-formula state."""

    def __init__(self, parser: Parser, formula: str) -> None:
        self.parser = parser
        self.formula = formula
        self.tokens = parser._lexer.tokenize(formula)
        self.index = 0
        self.depth = 0

    def run(self) -> Expr:
        tree = self._expression(0)
        token = self._peek()
        if token.kind is not TokenKind.END:
            raise self._unexpected(token)
        return tree

    # Token helpers

    def _peek(self) -> Token:
        return self.tokens[self.index]

    def _advance(self) -> Token:
        token = self.tokens[self.index]
        if token.kind is not TokenKind.END:  # END stays put, so peeking past it is safe
            self.index += 1
        return token

    # Grammar

    def _expression(self, min_bp: int) -> Expr:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise self._error("formula is nested too deeply", self._peek())
        left = self._operand()
        while True:
            token = self._peek()
            op = self.parser.follows.get(token.text) if token.kind is TokenKind.OP else None
            if op is None or op.precedence <= min_bp:
                break
            self._advance()
            if op.kind is Kind.POSTFIX:
                left = Postfix(op, left, self._postfix_arg(op), pos=token.start)
            else:
                # Left-associative: the right side must bind tighter than `op` itself, so
                # in `1 - 2 - 3` the second `-` waits for this loop: (- (- 1 2) 3).
                # Right-associative: allow the same precedence: (^ 2 (^ 3 2)).
                right_bp = op.precedence - 1 if op.right_assoc else op.precedence
                left = Infix(op, left, self._expression(right_bp), pos=token.start)
        self.depth -= 1
        return left

    def _operand(self) -> Expr:
        """What can start an expression: a number, a group, a term or a prefix operator."""
        token = self._advance()
        if token.kind is TokenKind.NUMBER:
            if len(token.text) > MAX_NUMBER_DIGITS:
                raise self._error(f"number is too long (at most {MAX_NUMBER_DIGITS} digits)", token)
            return Number(int(token.text), pos=token.start)
        if token.kind is TokenKind.LPAREN:
            inner = self._expression(0)
            closing = self._advance()
            if closing.kind is not TokenKind.RPAREN:
                raise self._error("expected ')'", closing)
            return inner
        if token.kind is TokenKind.OP and token.text in self.parser.starts:
            op = self.parser.starts[token.text]
            if op.kind is Kind.TERM:
                return Term(op, pos=token.start)
            return Prefix(op, self._expression(op.precedence), pos=token.start)
        raise self._unexpected(token)

    def _postfix_arg(self, op: Operator) -> int | None:
        if op.arg is Arg.NONE:
            return None
        token = self._peek()
        if token.kind is TokenKind.NUMBER:
            self._advance()
            return int(token.text)
        if op.arg is Arg.REQUIRED:
            raise self._error(f"{op.symbol!r} needs a number after it", token)
        return None

    # Errors

    def _error(self, message: str, token: Token) -> FormulaSyntaxError:
        return FormulaSyntaxError(message, self.formula, token.start)

    def _unexpected(self, token: Token) -> FormulaSyntaxError:
        match token.kind:
            case TokenKind.END:
                return self._error("unexpected end of formula", token)
            case TokenKind.WORD:
                return self._error(f"unknown operator {token.text!r}{self._hint(token)}", token)
            case TokenKind.OP if token.text not in self.parser.starts:
                return self._error(f"{token.text!r} needs a value before it", token)
            case _:
                return self._error(f"unexpected {token.text!r}", token)

    def _hint(self, token: Token) -> str:
        """Extra help for an unknown word, or '':

        - an operator of a pack that isn't loaded: ", which is in the 'fitd' pack (not loaded)"
        - a wrongly-cased operator: ", did you mean 'd'?"
        - a misspelling, of loaded or unloaded operators: ", did you mean 'fitd' (in ...)?"
        """
        word = token.text
        unloaded = self.parser._unloaded() if self.parser._unloaded else {}
        if word in unloaded:
            return f", which is in the {unloaded[word]!r} pack (not loaded)"
        loaded = self.parser.symbols
        same_but_case = [s for s in loaded if s.lower() == word.lower()]
        candidates = [*loaded, *unloaded]
        close = same_but_case or difflib.get_close_matches(word, candidates, cutoff=0.5)
        if not close:
            return ""

        def describe(symbol: str) -> str:
            if symbol in unloaded:
                return f"{symbol!r} (in the {unloaded[symbol]!r} pack, not loaded)"
            return repr(symbol)

        return ", did you mean " + " or ".join(describe(s) for s in close) + "?"
