"""
Allowlists for user-supplied values that the frontend displays.

Security note (audit finding #1, stored XSS): category and currency used to
be accepted as free text and were later rendered into the page as HTML.
Only accepting known values means nothing an attacker types in can be
interpreted as markup. The frontend also escapes these values, as a
second layer of defense.
"""

VALID_CATEGORIES = {
    "bills",
    "food",
    "eating out",
    "transport",
    "entertainment",
    "health",
    "other",
}

# Must match the <option> values of #currencySelect in frontend/index.html
VALID_CURRENCIES = {
    "£", "$", "€", "¥", "₹", "A$", "C$", "Fr", "kr", "₩", "R", "د.إ",
}


def clean_category(value, tx_type):
    """Return a safe category for this transaction type, or raise ValueError.

    Income has no category. For expenses, an empty value is stored as None
    (shown as "other"); anything else must be in VALID_CATEGORIES.
    """
    if tx_type != "expense":
        return None
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("category must be text.")
    value = value.strip().lower()
    if not value:
        return None
    if value not in VALID_CATEGORIES:
        raise ValueError(
            f"category must be one of: {', '.join(sorted(VALID_CATEGORIES))}."
        )
    return value


def clean_currency(value):
    """Return the currency symbol if it's supported, or raise ValueError."""
    if not isinstance(value, str) or value not in VALID_CURRENCIES:
        raise ValueError("Unsupported currency.")
    return value
