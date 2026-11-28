def clean_text(value, label, maximum, required=True):
    """Return the text without invisible characters and surrounding spaces."""
    if not isinstance(value, str):
        value = ""
    text = "".join(ch for ch in value if ch.isprintable()).strip()
    if required and not text:
        raise ValueError(f"Enter {label}.")
    if len(text) > maximum:
        raise ValueError(f"Keep {label} within {maximum} characters.")
    return text


def parse_whole_number(text):
    # int() also accepts "1_0", "+5" and non-ASCII digits, so check the text first.
    if isinstance(text, str) and text and len(text) <= 19 and text.isascii() and text.isdigit():
        return int(text)
    return None
