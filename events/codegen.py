import secrets
import string


LETTERS = string.ascii_uppercase
DIGITS = string.digits


def generate_code() -> str:
    """Gera código no padrão LLLNLNN (ex.: ABC1D23)."""
    return (
        secrets.choice(LETTERS)
        + secrets.choice(LETTERS)
        + secrets.choice(LETTERS)
        + secrets.choice(DIGITS)
        + secrets.choice(LETTERS)
        + secrets.choice(DIGITS)
        + secrets.choice(DIGITS)
    )