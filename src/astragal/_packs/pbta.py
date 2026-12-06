"""Powered by the Apocalypse: roll 2d6 plus a stat and read the tier.

    2d6+1 pbta      →  9 (pbta.tier: weak hit)
    2d6+3 pbta.adv  →  12 (pbta.tier: critical)

10 or more is a strong hit, 7-9 a weak hit, 6 or less a miss. `pbta.adv` is for advanced
moves, which add a fourth tier at 12 or more; games name it differently, so it's just
"critical" here. This is the simplest kind of pack: outcome keywords wrapping range
tables (see `Pack.outcome`).
"""

from astragal.pack import Pack
from astragal.rules import range_table
from astragal.version import __version__

pbta = Pack("pbta", version=__version__)  # shipped packs share the library's

TIERS = range_table({"10+": "strong hit", "7-9": "weak hit", "..6": "miss"})
ADVANCED_TIERS = range_table(
    {"12+": "critical", "10-11": "strong hit", "7-9": "weak hit", "..6": "miss"}
)

pbta.outcome("pbta", rules={"pbta.tier": TIERS})
# Both set pbta.tier, so `2d6 pbta pbta.adv` is caught when parsing ("already set").
pbta.outcome("pbta.adv", rules={"pbta.tier": ADVANCED_TIERS})

pbta.seal()
