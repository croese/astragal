"""Powered by the Apocalypse: roll 2d6 plus a stat and read the tier.

    2d6+1 pbta  →  9 (pbta.tier: weak hit)

10 or more is a strong hit, 7-9 a weak hit, 6 or less a miss. This is the simplest kind
of pack: one outcome keyword wrapping one range table (see `Pack.outcome`).
"""

from astragal.pack import Pack
from astragal.rules import range_table
from astragal.version import __version__

pbta = Pack("pbta", version=__version__)  # shipped packs share the library's

TIERS = range_table({"10+": "strong hit", "7-9": "weak hit", "..6": "miss"})

pbta.outcome("pbta", rules={"pbta.tier": TIERS})

pbta.seal()
