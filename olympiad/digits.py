LATIN = "0123456789"
PERSIAN = "۰۱۲۳۴۵۶۷۸۹"
ARABIC = "٠١٢٣٤٥٦٧٨٩"
TO_LATIN = str.maketrans(PERSIAN + ARABIC, LATIN * 2)


def ascii_digits(value):
    return value.translate(TO_LATIN) if isinstance(value, str) else value


def digit_variants(value):
    """Include legacy text stored in either numeral system in staff searches."""
    number = ascii_digits(value)
    if not any(char in LATIN for char in number):
        return {value}
    return {value, number, number.translate(str.maketrans(LATIN, PERSIAN)),
            number.translate(str.maketrans(LATIN, ARABIC))}
