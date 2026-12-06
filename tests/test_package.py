"""The public API: what `astragal` and `astragal.packs` export."""

import subprocess
import sys

import astragal
import astragal.packs
from astragal import Pack


def test_version() -> None:
    assert astragal.__version__ == "0.1.0"


def test_public_names() -> None:
    # Pinned, so the public API only changes on purpose: add a name here when you export it.
    assert sorted(astragal.__all__) == [
        "Arg",
        "Contract",
        "DeclaredRule",
        "Die",
        "DieRecord",
        "Face",
        "FormulaCheckError",
        "FormulaSyntaxError",
        "HashRng",
        "Keeps",
        "Kind",
        "Operator",
        "OutcomeValue",
        "Outcomes",
        "Pack",
        "PackConflictError",
        "Pool",
        "Pooled",
        "Precedence",
        "RecordFormatError",
        "Result",
        "Rng",
        "RollContext",
        "RollError",
        "RollRecord",
        "RolledDie",
        "Roller",
        "Rule",
        "RuleInput",
        "UnknownCounterError",
        "UnknownNameError",
        "UnknownOutcomeError",
        "Value",
        "Verification",
        "__version__",
        "as_result",
        "first_match",
        "load_records",
        "new_seed",
        "range_table",
        "reads",
        "verify",
    ]
    for name in astragal.__all__:
        assert hasattr(astragal, name), name


def test_shipped_packs_by_name() -> None:
    assert astragal.packs.SHIPPED == ("pbta", "fitd", "fate", "cofd", "sr", "genesys", "wildsea")
    assert sorted(astragal.packs.__all__) == sorted(
        ["SHIPPED", "load_shipped", *astragal.packs.SHIPPED]
    )
    for name in astragal.packs.SHIPPED:
        pack = getattr(astragal.packs, name)
        assert isinstance(pack, Pack)
        assert pack.name == name
        assert pack is astragal.packs.load_shipped(name)  # one object per pack
    assert dir(astragal.packs) == sorted(astragal.packs.__all__)


def test_shipped_packs_load_only_when_asked() -> None:
    # In a fresh interpreter, so this test's imports don't affect the others.
    script = (
        "import sys\n"
        "import astragal\n"
        "from astragal.packs import fate\n"
        "loaded = sorted(m for m in sys.modules if m.startswith('astragal._packs.'))\n"
        "print(' '.join(loaded))\n"
    )
    run = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert run.stdout.split() == ["astragal._packs.core", "astragal._packs.fate"]


def test_unknown_pack_names() -> None:
    try:
        astragal.packs.nope  # type: ignore[attr-defined]  # noqa: B018
    except AttributeError as error:
        assert "has no attribute 'nope'" in str(error)
    else:
        raise AssertionError("expected AttributeError")
