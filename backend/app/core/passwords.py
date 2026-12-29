"""Refuses the passwords an attacker tries first. Length limits are in the request schemas."""

import re

from app.core.errors import AppError

# The words most weak passwords are built from. Digits and symbols are ignored when comparing, so
# "welcome" also catches "Welcome@123".
COMMON_WORDS = frozenset(  # one block of words is easier to read and extend than 70 strings
    """
    abc abcd abcde abcdef abcdefg abcdefgh admin administrator allah asdf asdfgh asdfghjkl baby
    bangalore banyan batman bengaluru bharat changeme charlie chennai computer cricket default
    delhi demo dragon facebook football ganesh google guest hello hyderabad iloveyou india indian
    insta instagram jaihind jaimatadi jaishreeram jaisriram jesus krishna letmein login love
    loveyou master mobile monkey mumbai murugan nextbanyan omsairam owner pass passcode passw
    password princess qazwsx qwerty qwertyui qwertyuiop sachin sairam samsung secret shadow shiva
    staff starwars sunshine superman temp temporary test testing trustno unknown user welcome
    whatsapp zxcvbn zxcvbnm
    """.split()  # noqa: SIM905
)
LOOKALIKES = str.maketrans("@4310$5!7", "aaeiossit")
MIN_DIFFERENT = 4
MIN_PERSONAL = 3


def _letters(text: str) -> str:
    return re.sub(r"[^a-z]", "", text)


def _is_easy(password: str, personal: set[str]) -> bool:
    lower = password.lower()
    if len(set(lower)) < MIN_DIFFERENT or lower.isdigit():  # phone numbers and birthdays too
        return True
    # "P@ssw0rd2026": as typed, and with look-alikes turned back into letters.
    core = lower.strip("0123456789!@#$%^&*()-_=+.,?/ ")
    guesses = {_letters(lower), _letters(core.translate(LOOKALIKES))}
    return any(g in COMMON_WORDS or g in personal for g in guesses)


def check(password: str, *, email: str, full_name: str) -> None:
    """Raises 422 when the password is one of the obvious ones, including the person's own name."""
    local = _letters(email.partition("@")[0].lower())
    names = [_letters(part) for part in full_name.lower().split()]
    personal = {p for p in (local, *names, "".join(names)) if len(p) >= MIN_PERSONAL}
    if _is_easy(password, personal):
        raise AppError(
            422,
            "weak_password",
            "That password is easy to guess. Try three or four unrelated words, like "
            "“mango window tractor”.",
        )
