"""The building blocks of a document: layout blocks, companies, places and look-alike numbers."""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from faker import Faker

from pdfpii import checksums
from pdfpii.synth.people import Person, make_iban, make_nip, make_person, tag

# Marks that are not personal data. A trap looks like it and must stay readable. A neutral item
# is the contact data of a company: hiding it is neither required nor counted as a mistake.
TRAP, NEUTRAL = "TRAP", "NEUTRAL"

MONTHS_PL = [
    "stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września",
    "października", "listopada", "grudnia",
]  # fmt: skip

# Company names with a surname in them, the classic false alarm.
COMPANIES = {
    "pl": [
        "Nowak Transport sp. z o.o.", "Zakład Stolarski Zięba i Synowie", "Kowalski Instalacje S.A.",
        "Drukarnia Wrona sp. j.", "Mazur Budownictwo sp. z o.o.", "Kancelaria Sowa i Wspólnicy",
        "Browar Zieliński S.A.", "Piekarnia Dudek sp. j.", "Ogrody Kania sp. z o.o.",
    ],
    "en": [
        "Baker & Stone Ltd", "Harrington Logistics Ltd", "Whitfield Dental Care", "Marsh Analytics",
        "Penrose & Sons Ltd", "Cooper Hill Estates", "Lockwood Insurance plc", "Ellery Print Ltd",
        "Bradshaw Foods plc",
    ],
}  # fmt: skip
PLACES = {
    "pl": [
        "Muzeum im. Jacka Malczewskiego", "plac Piłsudskiego", "Teatr im. Juliusza Słowackiego",
        "rondo Dmowskiego", "Liceum im. Marii Skłodowskiej-Curie", "Most Poniatowskiego",
    ],
    "en": [
        "Charles Dickens Museum", "Queen Elizabeth Hall", "Victoria Station", "King George Square",
        "Royal Albert Hall", "Prince Charles Cinema",
    ],
}  # fmt: skip
HOSPITALS = {
    "pl": ["Szpital im. Mikołaja Kopernika", "Szpital im. Stefana Żeromskiego"],
    "en": ["St Thomas' Hospital", "King Edward VII Hospital"],
}


@dataclass(frozen=True)
class Block:
    """One piece of a page: `title`, `heading`, `text`, `right`, `small`, `gap`, `table`."""

    style: str
    text: str = ""
    rows: tuple[tuple[str, ...], ...] = ()
    widths: tuple[float, ...] = ()


@dataclass(frozen=True)
class Draft:
    """A document before layout. The header and the footer are printed on every page."""

    blocks: tuple[Block, ...]
    header: str = ""
    footer: str = ""


def title(text: str) -> Block:
    return Block("title", text)


def heading(text: str) -> Block:
    return Block("heading", text)


def text(*paragraphs: str) -> Block:
    return Block("text", "\n\n".join(paragraphs))


def right(value: str) -> Block:
    return Block("right", value)


def small(value: str) -> Block:
    return Block("small", value)


def table(rows: Sequence[Sequence[str]], widths: Sequence[float]) -> Block:
    """The first row is the header. The widths are shares of the page width."""
    return Block("table", rows=tuple(tuple(row) for row in rows), widths=tuple(widths))


@dataclass(frozen=True)
class Company:
    name: str
    address: str
    phone: str
    mail: str
    tax_id: str
    account: str


class World:
    """A seeded source of people, companies and numbers for one document."""

    def __init__(self, seed: str, language: str) -> None:
        self.rng = random.Random(seed)
        self.language = language
        self.fake = Faker("pl_PL" if language == "pl" else "en_GB")
        self.fake.seed_instance(self.rng.getrandbits(32))
        self._surnames: set[str] = set()

    def pick(self, options: Sequence[str]) -> str:
        return self.rng.choice(options)

    def person(self) -> Person:
        """A person whose surname no other person in this document has."""
        while True:
            person = make_person(self.rng, self.fake, self.language)
            if person.last["nom"][:5] not in self._surnames:
                self._surnames.add(person.last["nom"][:5])
                return person

    def company(self) -> Company:
        name = self.pick(COMPANIES[self.language])
        polish = self.language == "pl"
        other = make_person(self.rng, self.fake, self.language)
        domain = domain_name(name.split()[1 if polish else 0])
        return Company(
            name=tag(TRAP, name),
            address=tag(NEUTRAL, f"{other.street}, {other.town}"),
            phone=tag(NEUTRAL, other.phone),
            mail=tag(NEUTRAL, f"{'biuro' if polish else 'office'}@{domain}.example"),
            tax_id=tag(NEUTRAL, make_nip(self.rng)),
            account=tag(NEUTRAL, make_iban(self.rng, "PL" if polish else "GB")),
        )

    def place(self) -> str:
        return tag(TRAP, self.pick(PLACES[self.language]))

    def hospital(self) -> str:
        return tag(TRAP, self.pick(HOSPITALS[self.language]))

    def town(self) -> str:
        return tag(TRAP, self.fake.city())

    def day(self, first_year: int = 2023, last_year: int = 2025) -> date:
        start = date(first_year, 1, 1)
        return start + timedelta(days=self.rng.randrange((last_year - first_year + 1) * 365))

    def date(self, pattern: str = "", day: date | None = None) -> str:
        """A date that is not a date of birth."""
        day = day or self.day()
        if pattern:
            return tag(TRAP, day.strftime(pattern))
        if self.language == "pl":
            return tag(TRAP, f"{day.day} {MONTHS_PL[day.month - 1]} {day.year}")
        return tag(TRAP, f"{day.day} {day:%B %Y}")

    def _digits(self, count: int) -> str:
        first = str(self.rng.randint(1, 9))
        return first + "".join(str(self.rng.randrange(10)) for _ in range(count - 1))

    def order_number(self) -> str:
        """Eleven digits like a PESEL number, with a wrong check digit."""
        while checksums.is_pesel(number := self._digits(11)):
            pass
        return tag(TRAP, number)

    def client_number(self) -> str:
        """Ten digits like a NIP number, with a wrong check digit."""
        while checksums.is_nip(number := self._digits(10)):
            pass
        return tag(TRAP, number)

    def parcel_number(self) -> str:
        """Sixteen digits in groups like a payment card, with a wrong check digit."""
        while checksums.is_card(number := self._digits(16)):
            pass
        return tag(TRAP, " ".join(number[i : i + 4] for i in range(0, 16, 4)))

    def contract_number(self) -> str:
        return tag(
            TRAP,
            f"{self.pick(['UM', 'KT', 'ZL', 'FV'])}/{self._digits(4)}/{self._digits(6)}",
        )

    def amount(self, low: int = 40, high: int = 9000) -> str:
        value = self.rng.randint(low * 100, high * 100) / 100
        if self.language == "pl":
            return f"{value:,.2f} zł".replace(",", " ").replace(".", ",")
        return f"£{value:,.2f}"


def domain_name(word: str) -> str:
    table = str.maketrans("ąćęłńóśźż", "acelnoszz")
    return "".join(c for c in word.lower().translate(table) if c.isascii() and c.isalnum())
