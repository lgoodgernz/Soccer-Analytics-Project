#Terminal Helpers
from datetime import date, datetime
from decimal import Decimal


def banner(title):
    """Print a section heading."""
    line = "=" * max(len(title) + 4, 44)
    print(f"\n{line}\n  {title}\n{line}")


def ask(prompt, required=True):
    suffix = "" if required else " (optional, press Enter to skip)"
    while True:
        text = input(f"{prompt}{suffix}: ").strip()
        if text:
            return text
        if not required:
            return None
        print("  This field is required.")


def _range_message(lo, hi):
    """Error text for a number outside its allowed range."""
    if lo is not None and hi is not None:
        return f"Value must be between {lo} and {hi}."
    if lo is not None:
        return f"Value must be at least {lo}."
    return f"Value must be at most {hi}."


def ask_int(prompt, required=True, lo=None, hi=None, lookup=None):
    """Ask for a whole number. If `lookup` is given, typing ? runs it to show IDs."""
    hint = " (type ? to look up)" if lookup else ""
    while True:
        raw = ask(prompt + hint, required)
        if raw is None:
            return None
        if raw == "?" and lookup:
            lookup()
            continue
        try:
            value = int(raw)
        except ValueError:
            print("  Please enter a whole number.")
            continue
        if (lo is not None and value < lo) or (hi is not None and value > hi):
            print(f"  {_range_message(lo, hi)}")
            continue
        return value


def ask_float(prompt, required=True, lo=None, hi=None):
    """Ask for a decimal number."""
    while True:
        raw = ask(prompt, required)
        if raw is None:
            return None
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number, e.g. 55.5")
            continue
        if (lo is not None and value < lo) or (hi is not None and value > hi):
            print(f"  {_range_message(lo, hi)}")
            continue
        return value


def ask_date(prompt, required=True):
    """Ask for a date written as YYYY-MM-DD. Returns a datetime.date."""
    while True:
        raw = ask(f"{prompt} (YYYY-MM-DD)", required)
        if raw is None:
            return None
        try:
            return datetime.strptime(raw, "%Y-%m-%d").date()
        except ValueError:
            print("  Please use the format YYYY-MM-DD, e.g. 2025-09-14.")


def ask_choice(prompt, choices, required=True):
    """Ask the user to type one of `choices` (case-insensitive)."""
    options = {c.lower(): c for c in choices}
    while True:
        raw = ask(f"{prompt} [{' / '.join(choices)}]", required)
        if raw is None:
            return None
        if raw.lower() in options:
            return options[raw.lower()]
        print(f"  Please choose one of: {', '.join(choices)}")


def ask_yes_no(prompt, default=False):
    """Ask a yes/no question."""
    hint = "Y/n" if default else "y/N"
    raw = input(f"{prompt} [{hint}]: ").strip().lower()
    if not raw:
        return default
    return raw in ("y", "yes")


def _format_value(value):
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float):
        return f"{value:.2f}"
    if isinstance(value, Decimal):
        return f"{value:.2f}" if value != value.to_integral_value() else str(int(value))
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def print_table(columns, rows, title=None):
    """Print rows as an aligned text table."""
    if title:
        print(f"\n{title}")
    if not rows:
        print("  (no rows)")
        return
    cells = [[_format_value(v) for v in row] for row in rows]
    widths = [max(len(str(col)), *(len(r[i]) for r in cells)) for i, col in enumerate(columns)]
    header = " | ".join(str(col).ljust(widths[i]) for i, col in enumerate(columns))
    print(header)
    print("-+-".join("-" * w for w in widths))
    for r in cells:
        print(" | ".join(r[i].ljust(widths[i]) for i in range(len(columns))))


def print_pairs(pairs, indent=2):
    """Print (label, value) pairs as an aligned list."""
    width = max(len(label) for label, _ in pairs)
    for label, value in pairs:
        print(f"{' ' * indent}{label.ljust(width)} : {_format_value(value)}")
