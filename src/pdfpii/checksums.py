"""Checksums that tell a real identifier from a number that only looks like one."""

from __future__ import annotations

from datetime import date

# Length of an IBAN in some countries (ISO 13616 registry).
IBAN_LENGTHS = {
    "AT": 20, "BE": 16, "CH": 21, "CZ": 24, "DE": 22, "DK": 18, "ES": 24, "FI": 18, "FR": 27,
    "GB": 22, "IE": 22, "IT": 27, "LT": 20, "NL": 18, "NO": 15, "PL": 28, "PT": 25, "SE": 24,
    "SK": 24, "UA": 29,
}  # fmt: skip

PESEL_WEIGHTS = (1, 3, 7, 9, 1, 3, 7, 9, 1, 3)
NIP_WEIGHTS = (6, 5, 7, 2, 3, 4, 5, 6, 7)
# The month of a PESEL number also carries the century.
PESEL_CENTURIES = {0: 1900, 20: 2000, 40: 2100, 60: 2200, 80: 1800}


def pesel_check_digit(first_ten: str) -> int:
    total = sum(w * int(d) for w, d in zip(PESEL_WEIGHTS, first_ten, strict=True))
    return -total % 10


def is_pesel(digits: str) -> bool:
    """The Polish national identification number: a date of birth, a serial and a check digit."""
    if len(digits) != 11 or not digits.isdecimal():
        return False
    month = int(digits[2:4])
    try:
        date(
            PESEL_CENTURIES[month // 20 * 20] + int(digits[:2]),
            month % 20,
            int(digits[4:6]),
        )
    except ValueError:
        return False
    return pesel_check_digit(digits[:10]) == int(digits[10])


def nip_check_digit(first_nine: str) -> int:
    """The check digit of a Polish tax number; 10 means that no such number is issued."""
    return sum(w * int(d) for w, d in zip(NIP_WEIGHTS, first_nine, strict=True)) % 11


def is_nip(digits: str) -> bool:
    """The Polish tax identification number."""
    if len(digits) != 10 or not digits.isdecimal() or digits == "0" * 10:
        return False
    return nip_check_digit(digits[:9]) == int(digits[9])


def iban_remainder(iban: str) -> int:
    rearranged = iban[4:] + iban[:4]
    return int("".join(str(int(character, 36)) for character in rearranged)) % 97


def is_iban(iban: str) -> bool:
    """An international bank account number: length per country and the ISO 7064 checksum."""
    if not (iban.isascii() and iban.isalnum() and iban[:2].isalpha() and iban[2:4].isdecimal()):
        return False
    expected = IBAN_LENGTHS.get(iban[:2].upper())
    if (expected is not None and len(iban) != expected) or not 15 <= len(iban) <= 34:
        return False
    return iban_remainder(iban) == 1


def luhn_check_digit(first: str) -> int:
    total = 0
    for position, digit in enumerate(reversed(first)):
        doubled = int(digit) * (2 if position % 2 == 0 else 1)
        total += doubled - 9 if doubled > 9 else doubled
    return -total % 10


def is_card(digits: str) -> bool:
    """A payment card number: 13 to 19 digits with the Luhn check digit."""
    if not (13 <= len(digits) <= 19 and digits.isdecimal()) or len(set(digits)) == 1:
        return False
    return luhn_check_digit(digits[:-1]) == int(digits[-1])
