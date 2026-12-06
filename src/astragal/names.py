"""Names of the values on a result: counters (`total`) and outcomes (`pbta.tier`)."""


def is_value_name(name: str) -> bool:
    """Core names are plain identifiers (`total`); pack names are dotted (`wod.successes`)."""
    return all(part.isidentifier() for part in name.split("."))
