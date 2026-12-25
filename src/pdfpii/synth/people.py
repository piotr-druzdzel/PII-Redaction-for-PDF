"""Invented people: names with their Polish cases, and contacts that cannot belong to anyone.

Every person is a random combination of common names, streets and towns. Identifiers pass their
checksum but sit in ranges that are never issued, see `Person`.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date

from faker import Faker

from pdfpii.checksums import iban_remainder, nip_check_digit, pesel_check_digit
from pdfpii.spans import Kind

# Nominative, genitive, dative, accusative, instrumental, vocative.
MEN = [
    "Jan Jana Janowi Jana Janem Janie",
    "Piotr Piotra Piotrowi Piotra Piotrem Piotrze",
    "Tomasz Tomasza Tomaszowi Tomasza Tomaszem Tomaszu",
    "Marek Marka Markowi Marka Markiem Marku",
    "Paweł Pawła Pawłowi Pawła Pawłem Pawle",
    "Krzysztof Krzysztofa Krzysztofowi Krzysztofa Krzysztofem Krzysztofie",
    "Michał Michała Michałowi Michała Michałem Michale",
    "Łukasz Łukasza Łukaszowi Łukasza Łukaszem Łukaszu",
    "Grzegorz Grzegorza Grzegorzowi Grzegorza Grzegorzem Grzegorzu",
    "Wojciech Wojciecha Wojciechowi Wojciecha Wojciechem Wojciechu",
    "Kacper Kacpra Kacprowi Kacpra Kacprem Kacprze",
    "Jakub Jakuba Jakubowi Jakuba Jakubem Jakubie",
]
WOMEN = [
    "Anna Anny Annie Annę Anną Anno",
    "Katarzyna Katarzyny Katarzynie Katarzynę Katarzyną Katarzyno",
    "Maria Marii Marii Marię Marią Mario",
    "Małgorzata Małgorzaty Małgorzacie Małgorzatę Małgorzatą Małgorzato",
    "Agnieszka Agnieszki Agnieszce Agnieszkę Agnieszką Agnieszko",
    "Barbara Barbary Barbarze Barbarę Barbarą Barbaro",
    "Ewa Ewy Ewie Ewę Ewą Ewo",
    "Magdalena Magdaleny Magdalenie Magdalenę Magdaleną Magdaleno",
    "Joanna Joanny Joannie Joannę Joanną Joanno",
    "Zofia Zofii Zofii Zofię Zofią Zofio",
    "Natalia Natalii Natalii Natalię Natalią Natalio",
    "Dorota Doroty Dorocie Dorotę Dorotą Doroto",
]
# Surnames that behave like adjectives: the stem before -ski, -cki.
ADJECTIVAL = [
    "Kowalsk", "Wiśniewsk", "Zielińsk", "Jankowsk", "Szymańsk", "Dąbrowsk", "Krawczyńsk",
    "Piotrowsk", "Grabowsk", "Pawłowsk", "Jabłońsk", "Sawick", "Borowsk", "Rutkowsk",
]  # fmt: skip
# Nouns. Women with these surnames do not decline them. Several are also everyday words.
NOUNS = [
    "Nowak Nowaka Nowakowi Nowaka Nowakiem",
    "Wójcik Wójcika Wójcikowi Wójcika Wójcikiem",
    "Kowalczyk Kowalczyka Kowalczykowi Kowalczyka Kowalczykiem",
    "Mazur Mazura Mazurowi Mazura Mazurem",
    "Dudek Dudka Dudkowi Dudka Dudkiem",
    "Wróbel Wróbla Wróblowi Wróbla Wróblem",
    "Zając Zająca Zającowi Zająca Zającem",
    "Król Króla Królowi Króla Królem",
    "Stępień Stępnia Stępniowi Stępnia Stępniem",
    "Kozioł Kozła Kozłowi Kozła Kozłem",
    "Gołąb Gołębia Gołębiowi Gołębia Gołębiem",
]
# Nouns in -a, declined the same way for men and women.
NOUNS_IN_A = [
    "Zięba Zięby Ziębie Ziębę Ziębą",
    "Sikora Sikory Sikorze Sikorę Sikorą",
    "Wrona Wrony Wronie Wronę Wroną",
    "Kania Kani Kani Kanię Kanią",
    "Sowa Sowy Sowie Sowę Sową",
]
CASES = ("nom", "gen", "dat", "acc", "ins", "voc")

ENGLISH_MEN = [
    "James", "Oliver", "Thomas", "George", "Henry", "Daniel", "Samuel", "Mark", "Peter",
    "Adam", "Simon", "Will", "Owen", "Rajesh", "Kwame", "Tomasz",
]  # fmt: skip
ENGLISH_WOMEN = [
    "Emily", "Grace", "Charlotte", "Hannah", "Rose", "Laura", "Olivia", "Sarah", "Helen",
    "Amy", "Joy", "Claire", "Priya", "Ngozi", "Agnieszka", "Siân",
]  # fmt: skip
# Many of these are also everyday words, which is what makes them hard.
ENGLISH_SURNAMES = [
    "Stone", "Baker", "Field", "Price", "Long", "May", "Hill", "Marsh", "Cooper", "Whitfield",
    "Okafor", "Patel", "Harrington", "Ashdown", "Penrose", "Lockwood", "Bradshaw", "Nowak",
    "Fairbairn", "O'Connell", "Smith-Jones", "Ellery", "Thackeray", "Winslow", "Mensah",
]  # fmt: skip
STREET_TYPES = ["Road", "Street", "Lane", "Close", "Avenue", "Gardens"]

# Card numbers that payment companies publish for testing. No account is behind them.
TEST_CARDS = [
    "4111 1111 1111 1111", "4012 8888 8888 1881", "4242 4242 4242 4242", "5555 5555 5555 4444",
    "5105 1051 0510 5100", "2223 0031 2200 3222", "6011 1111 1111 1117", "6011 0009 9013 9424",
    "3566 0020 2036 0505", "3782 822463 10005", "3714 496353 98431",
]  # fmt: skip


def tag(kind: Kind | str, value: str) -> str:
    """Mark a value inside a template; `render` takes the marks off and remembers where it was."""
    return f"⟦{kind}|{value}⟧"


def ascii_only(name: str) -> str:
    table = str.maketrans("ąćęłńóśźżâ'", "acelnoszza-")
    return name.lower().translate(table).replace("-", "")


@dataclass(frozen=True)
class Person:
    """An invented person. The attributes give plain text; `tag` is applied by the templates.

    - PESEL: valid checksum and date, but with the century code of the years 2200 to 2299.
    - NIP: valid checksum, but with a prefix `x00`, which the XML schemas of the Polish
      Ministry of Finance reject.
    - IBAN: valid checksum, but with the placeholders 0000 (Poland) and TEST (United Kingdom) in
      the place of the bank code.
    - Cards: published test numbers. E-mail: example.com, example.org, example.net.
    - Phones: the ranges Ofcom reserves for fiction; in Poland, where no such range is known to
      the author, the area code 99, which is not in the numbering plan.
    """

    first: dict[str, str]
    last: dict[str, str]
    woman: bool
    born: date
    street: str
    town: str
    phone: str
    email: str
    pesel: str
    nip: str
    iban: str
    card: str

    def name(self, case: str = "nom") -> str:
        last = self.last["nom" if case == "voc" else case]
        return tag(Kind.PERSON, f"{self.first[case]} {last}")

    def first_name(self, case: str = "nom") -> str:
        return tag(Kind.PERSON, self.first[case])

    def last_name(self, case: str = "nom") -> str:
        return tag(Kind.PERSON, self.last[case])

    @property
    def lower(self) -> str:
        return tag(Kind.PERSON, f"{self.first['nom']} {self.last['nom']}".lower())

    @property
    def register(self) -> str:
        """The way registers and tables write names: SURNAME First."""
        return tag(Kind.PERSON, f"{self.last['nom'].upper()} {self.first['nom']}")

    @property
    def initial(self) -> str:
        return tag(Kind.PERSON, f"{self.first['nom'][0]}. {self.last['nom']}")

    @property
    def address(self) -> str:
        return tag(Kind.ADDRESS, f"{self.street}, {self.town}")

    @property
    def address_lines(self) -> str:
        return tag(Kind.ADDRESS, f"{self.street}\n{self.town}")

    @property
    def mail(self) -> str:
        return tag(Kind.EMAIL, self.email)

    @property
    def tel(self) -> str:
        return tag(Kind.PHONE, self.phone)

    @property
    def national_id(self) -> str:
        return tag(Kind.NATIONAL_ID, self.pesel)

    @property
    def tax_id(self) -> str:
        return tag(Kind.TAX_ID, self.nip)

    @property
    def account(self) -> str:
        return tag(Kind.BANK_ACCOUNT, self.iban)

    @property
    def payment_card(self) -> str:
        return tag(Kind.CARD, self.card)

    def birth(self, pattern: str) -> str:
        return tag(Kind.BIRTH_DATE, self.born.strftime(pattern))


def _digits(rng: random.Random, count: int) -> str:
    return "".join(str(rng.randrange(10)) for _ in range(count))


def make_pesel(rng: random.Random, born: date, woman: bool) -> str:
    serial = _digits(rng, 3) + str(rng.randrange(5) * 2 + (0 if woman else 1))
    first = f"{born:%y}{born.month + 60:02d}{born:%d}{serial}"
    return first + str(pesel_check_digit(first))


def make_nip(rng: random.Random) -> str:
    while True:
        first = f"{rng.randint(1, 9)}00{_digits(rng, 6)}"
        if (check := nip_check_digit(first)) < 10:
            number = f"{first}{check}"
            return f"{number[:3]}-{number[3:6]}-{number[6:8]}-{number[8:]}"


def make_iban(rng: random.Random, country: str) -> str:
    account = "0000" + _digits(rng, 20) if country == "PL" else "TEST" + _digits(rng, 14)
    check = 98 - iban_remainder(f"{country}00{account}")
    iban = f"{country}{check:02d}{account}"
    return " ".join(iban[i : i + 4] for i in range(0, len(iban), 4))


def _polish_name(rng: random.Random, woman: bool) -> tuple[dict[str, str], dict[str, str]]:
    first = dict(zip(CASES, rng.choice(WOMEN if woman else MEN).split(), strict=True))
    sort = rng.random()
    if sort < 0.45:
        stem = rng.choice(ADJECTIVAL)
        endings = "a iej iej ą ą" if woman else "i iego iemu iego im"
        forms = [stem + ending for ending in endings.split()]
    elif sort < 0.8:
        forms = rng.choice(NOUNS).split()
        forms = [forms[0]] * 5 if woman else forms
    else:
        forms = rng.choice(NOUNS_IN_A).split()
    return first, dict(zip(CASES, forms, strict=False))


def make_person(rng: random.Random, fake: Faker, language: str) -> Person:
    woman = rng.random() < 0.5
    born = date(rng.randint(1950, 2004), rng.randint(1, 12), rng.randint(1, 28))
    if language == "pl":
        first, last = _polish_name(rng, woman)
        flat = f"/{rng.randint(1, 60)}" if rng.random() < 0.6 else ""
        street = f"ul. {fake.street_name()} {rng.randint(1, 140)}{flat}"
        town = f"{fake.postcode()} {fake.city()}"
        phone = rng.choice(["+48 99 {} {} {}", "99 {} {} {}", "+48 99{}{}{}"]).format(
            _digits(rng, 3), _digits(rng, 2), _digits(rng, 2)
        )
        country = "PL"
    else:
        name = rng.choice(ENGLISH_WOMEN if woman else ENGLISH_MEN)
        surname = rng.choice(ENGLISH_SURNAMES)
        first, last = dict.fromkeys(CASES, name), dict.fromkeys(CASES, surname)
        flat = f"Flat {rng.randint(1, 30)}, " if rng.random() < 0.3 else ""
        street = f"{flat}{rng.randint(1, 180)} {fake.last_name()} {rng.choice(STREET_TYPES)}"
        town = f"{fake.city()}, {fake.postcode()}"
        phone = rng.choice(["07700 900{}", "+44 7700 900{}", "020 7946 0{}", "(0113) 496 0{}"])
        phone = phone.format(_digits(rng, 3))
        country = "GB"
    given, family = ascii_only(first["nom"]), ascii_only(last["nom"])
    local = rng.choice(["{f}.{l}", "{i}{l}", "{l}.{f}", "{f}{y}", "{f}_{l}{y}"]).format(
        f=given, l=family, i=given[0], y=f"{born:%y}"
    )
    return Person(
        first=first,
        last=last,
        woman=woman,
        born=born,
        street=street,
        town=town,
        phone=phone,
        email=f"{local}@example.{rng.choice(['com', 'org', 'net'])}",
        pesel=make_pesel(rng, born, woman),
        nip=make_nip(rng),
        iban=make_iban(rng, country),
        card=rng.choice(TEST_CARDS),
    )
