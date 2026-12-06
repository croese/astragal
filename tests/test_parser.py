import pytest

from astragal import Arg, FormulaSyntaxError, Pack, Precedence, Roller
from astragal.context import RollContext
from astragal.tree import Postfix
from astragal.values import Value


def parse(formula: str, *packs: Pack) -> str:
    return str(Roller(packs).parse(formula))


def first(ctx: RollContext, left: Value, right: Value) -> Value:
    return left


def same_post(ctx: RollContext, operand: Value, arg: int | None) -> Value:
    return operand


def extras() -> Pack:
    """A test pack with an outcome reader, a right-associative infix and a required arg."""
    pack = Pack("extra")
    pack.postfix("fitd", precedence=Precedence.OUTCOME)(same_post)
    pack.infix("^", precedence=35, right_assoc=True)(first)
    pack.postfix("x", precedence=Precedence.MODIFIER, arg=Arg.REQUIRED)(same_post)
    return pack


@pytest.mark.parametrize(
    ("formula", "tree"),
    [
        ("7", "7"),
        ("3d6+2", "(+ (d 3 6) 2)"),
        ("d20+5", "(+ (d 20) 5)"),
        ("1+2*3", "(+ 1 (* 2 3))"),
        ("(1+2)*3", "(* (+ 1 2) 3)"),
        ("1-2-3", "(- (- 1 2) 3)"),
        ("8/2/2", "(/ (/ 8 2) 2)"),
        ("-3d6", "(- (d 3 6))"),
        ("2 - -1", "(- 2 (- 1))"),
        ("4d6kh3", "(kh (d 4 6) 3)"),
        ("4d6kh", "(kh (d 4 6))"),
        ("4d6kh3+1", "(+ (kh (d 4 6) 3) 1)"),
        ("2d20kl1*2", "(* (kl (d 2 20) 1) 2)"),
        ("3d6kh2kl1", "(kl (kh (d 3 6) 2) 1)"),
        ("(1+2)d6", "(d (+ 1 2) 6)"),
        ("8d10>=8", "(>= (d 8 10) 8)"),
        ("4d6kh3>=5", "(>= (kh (d 4 6) 3) 5)"),
        ("2d6<=3", "(<= (d 2 6) 3)"),
        (" 3 d 6 ", "(d 3 6)"),
        ("((3))", "3"),
    ],
)
def test_core_formulas(formula: str, tree: str) -> None:
    assert parse(formula) == tree


@pytest.mark.parametrize(
    ("formula", "tree"),
    [
        ("2d6+1 fitd", "(fitd (+ (d 2 6) 1))"),  # outcome reads the whole roll
        ("2^3^2", "(^ 2 (^ 3 2))"),  # right-associative
        ("2*3^2", "(* 2 (^ 3 2))"),  # custom precedence between PRODUCT and PREFIX
        ("4d6x2", "(x (d 4 6) 2)"),
    ],
)
def test_pack_formulas(formula: str, tree: str) -> None:
    assert parse(formula, extras()) == tree


def test_nodes_record_their_pack() -> None:
    tree = Roller([extras()]).parse("3d6 fitd")
    assert isinstance(tree, Postfix)
    assert tree.op.pack == "extra"
    assert str(tree.operand) == "(d 3 6)"


@pytest.mark.parametrize(
    ("formula", "message", "position"),
    [
        ("", "unexpected end of formula", 0),
        ("3d", "unexpected end of formula", 2),
        ("(1+2", "expected ')'", 4),
        ("1+2)", "unexpected ')'", 3),
        ("*3", "'*' needs a value before it", 0),
        ("3 4", "unexpected '4'", 2),
        ("3d6 fitd", "unknown operator 'fitd', which is in the 'fitd' pack (not loaded)", 4),
        ("3D6", "unknown operator 'D', did you mean 'd'?", 1),
        ("4d6kj3", "unknown operator 'kj', did you mean 'kl' or 'kh'?", 3),
        ("3d6#", "unexpected character '#'", 3),
        ("1" + "0" * 15, "number is too long (at most 15 digits)", 0),
        ("1+" * 250 + "1", "formula is too long (at most 500 characters)", 500),
    ],
)
def test_syntax_errors(formula: str, message: str, position: int) -> None:
    with pytest.raises(FormulaSyntaxError) as info:
        Roller().parse(formula)
    assert info.value.message == message
    assert info.value.position == position


def test_required_arg_missing() -> None:
    with pytest.raises(FormulaSyntaxError, match="'x' needs a number after it"):
        Roller([extras()]).parse("4d6x+1")


@pytest.mark.parametrize("formula", ["(" * 150 + "1" + ")" * 150, "-" * 150 + "1"])
def test_deep_nesting_is_a_syntax_error(formula: str) -> None:
    with pytest.raises(FormulaSyntaxError, match="nested too deeply"):
        Roller().parse(formula)


def test_long_chain_within_limit_parses() -> None:
    # 499 characters, ~250 levels deep: fine for str() and the evaluator's recursion.
    tree = Roller().parse("1+" * 249 + "1")
    assert str(tree).count("+") == 249
