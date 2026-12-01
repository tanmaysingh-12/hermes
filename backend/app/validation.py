"""
Allowlists for user-supplied values that the frontend displays.

Security note (audit finding #1, stored XSS): category and currency used to
be accepted as free text and were later rendered into the page as HTML.
Only accepting known values means nothing an attacker types in can be
interpreted as markup. The frontend also escapes these values, as a
second layer of defense.
"""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from flask import request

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
        raise ValidationError("category must be text.")
    value = value.strip().lower()
    if not value:
        return None
    if value not in VALID_CATEGORIES:
        raise ValidationError(
            f"category must be one of: {', '.join(sorted(VALID_CATEGORIES))}."
        )
    return value


def clean_currency(value):
    """Return the currency symbol if it's supported, or raise ValueError."""
    if not isinstance(value, str) or value not in VALID_CURRENCIES:
        raise ValidationError("Unsupported currency.")
    return value


# ---------------------------------------------------------------------------
# Request input parsing (audit finding #9).
#
# Routes used to assume every field had the right type, so a number where a
# date belonged, "NaN" as an amount, or month=13 raised an unhandled
# exception (HTTP 500). Some bad values only failed in PostgreSQL, at commit
# time. Every parser below either returns a clean value or raises
# ValidationError, which the app turns into a 400 with a readable message.
# ---------------------------------------------------------------------------
MAX_NAME_LENGTH = 120
MAX_AMOUNT = Decimal("999999999.99")  # fits NUMERIC(12, 2) with room to spare
MIN_YEAR, MAX_YEAR = 1900, 2100
DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y")


class ValidationError(ValueError):
    """Bad client input. Registered in create_app() as an HTTP 400."""


def json_body():
    """The request's JSON body, which must be an object ({...})."""
    data = request.get_json(silent=True)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object.")
    return data


def parse_text(value, field, max_length=MAX_NAME_LENGTH):
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} is required.")
    value = value.strip()
    if len(value) > max_length:
        raise ValidationError(f"{field} must be {max_length} characters or fewer.")
    return value


def parse_choice(value, choices, field):
    if not isinstance(value, str) or value not in choices:
        raise ValidationError(f"{field} must be one of: {', '.join(sorted(choices))}.")
    return value


def parse_amount(value, field="amount"):
    """A positive amount with at most 2 decimal places worth keeping."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValidationError(f"{field} must be a number.")
    try:
        amount = Decimal(str(value).strip())
    except InvalidOperation:
        raise ValidationError(f"{field} must be a number.") from None
    if not amount.is_finite():
        raise ValidationError(f"{field} must be a number.")
    # Check the size before rounding: quantize() itself fails on huge values.
    if amount > MAX_AMOUNT:
        raise ValidationError(f"{field} must be at most {MAX_AMOUNT:,}.")
    amount = amount.quantize(Decimal("0.01"))
    if amount <= 0:
        raise ValidationError(f"{field} must be greater than zero.")
    return amount


def parse_date(value, field="date", formats=DATE_FORMATS):
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be a date like 2026-12-31.")
    for fmt in formats:
        try:
            parsed = datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            continue
        if not MIN_YEAR <= parsed.year <= MAX_YEAR:
            raise ValidationError(f"{field} must be between {MIN_YEAR} and {MAX_YEAR}.")
        return parsed
    raise ValidationError(f"{field} must be a date like 2026-12-31.")


def parse_bool(value, field):
    if not isinstance(value, bool):
        raise ValidationError(f"{field} must be true or false.")
    return value


def parse_people(value, field="split_people"):
    if value in (None, ""):
        return []
    if not isinstance(value, list) or len(value) > 50:
        raise ValidationError(f"{field} must be a list of up to 50 names.")
    return [parse_text(p, "Each person's name", max_length=60) for p in value]


def query_int(name, minimum, maximum, default=None):
    """An optional integer query parameter, checked against a range."""
    raw = request.args.get(name)
    if raw in (None, ""):
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValidationError(f"{name} must be a whole number.") from None
    if not minimum <= value <= maximum:
        raise ValidationError(f"{name} must be between {minimum} and {maximum}.")
    return value


# ---------------------------------------------------------------------------
# CSV formula injection (audit finding #5).
#
# Spreadsheet apps treat a cell starting with = + - @ (or a tab/CR before
# one) as a formula. Prefixing ' makes them display it as plain text.
# ---------------------------------------------------------------------------
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value):
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def csv_unescape(value):
    """Undo csv_safe() on import so the ' doesn't pile up on each round trip."""
    if isinstance(value, str) and value.startswith("'") and value[1:].startswith(FORMULA_PREFIXES):
        return value[1:]
    return value
