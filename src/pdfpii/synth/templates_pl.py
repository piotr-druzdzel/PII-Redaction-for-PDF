"""Polish documents. `TUNING` and `TEST` hold different templates of the same six types."""

from __future__ import annotations

from collections.abc import Callable

from pdfpii.synth.world import Draft, World, heading, right, small, table, text, title

# ------------------------------------------------------------------ tuning part


def hr_tuning(w: World) -> Draft:
    a, boss, c = w.person(), w.person(), w.company()
    return Draft(
        header=f"{c.name}    {c.address}",
        footer=f"Sprawę prowadzi: {boss.name()}, tel. {boss.tel}",
        blocks=(
            right(f"{w.town()}, {w.date()}"),
            text(f"Sz. P.\n{a.name()}\n{a.address_lines}"),
            title("Zmiana warunków zatrudnienia"),
            text(
                f"{'Szanowna Pani' if a.woman else 'Szanowny Panie'} {a.first_name('voc')},",
                f"informujemy, że od dnia {w.date()} zmienia się wymiar czasu pracy określony "
                f"w umowie nr {w.contract_number()}. Nowe wynagrodzenie zasadnicze wynosi "
                f"{w.amount(5000, 9900)} brutto i będzie przekazywane na rachunek {a.account}.",
                f"Przełożonym pozostaje {boss.name()}. Prosimy o potwierdzenie danych: "
                f"PESEL {a.national_id}, data urodzenia {a.birth('%d.%m.%Y')}, e-mail {a.mail}.",
                f"Szkolenie wstępne odbędzie się w budynku {w.place()}. W sprawach kadrowych "
                f"prosimy kontaktować się z {boss.name('ins')} pod numerem {boss.tel}.",
            ),
            text(f"Z poważaniem\n{boss.name()}\nDział Kadr"),
        ),
    )


def invoice_tuning(w: World) -> Draft:
    a, c = w.person(), w.company()
    return Draft(
        footer=f"{c.name}, NIP {c.tax_id}, konto {c.account}",
        blocks=(
            title(f"Faktura {w.contract_number()}"),
            text(
                f"Data wystawienia: {w.date('%d.%m.%Y')}\nTermin płatności: {w.date('%d.%m.%Y')}\n"
                f"Numer zamówienia: {w.order_number()}"
            ),
            heading("Nabywca"),
            text(f"{a.name()}\n{a.address_lines}\nNIP: {a.tax_id}\nTelefon: {a.tel}\n{a.mail}"),
            table(
                [
                    ["Lp.", "Usługa", "Ilość", "Kwota"],
                    ["1", "Przegląd instalacji", "1", w.amount()],
                    ["2", "Wymiana filtrów", "3", w.amount()],
                    ["3", "Dojazd serwisu", "1", w.amount()],
                ],
                [0.1, 0.5, 0.15, 0.25],
            ),
            text(
                f"Zapłacono kartą {a.payment_card}. Przesyłka nr {w.parcel_number()}.",
                f"Towar odebrał(a): {a.initial}",
            ),
        ),
    )


def thread_tuning(w: World) -> Draft:
    a, b, d = w.person(), w.person(), w.person()
    return Draft(
        blocks=(
            title("Re: reklamacja sprzętu"),
            small(
                f"Od: {a.name()} <{a.mail}>\nDo: {b.name()} <{b.mail}>\n"
                f"Wysłano: {w.date('%Y-%m-%d')} 09:14"
            ),
            text(
                f"Cześć {b.first_name('voc')},",
                f"rozmawiałam wczoraj z {d.name('ins')} i ustaliłyśmy, że sprzęt trzeba odebrać "
                f"od {d.last_name('gen')} osobiście. Adres to {d.address}, telefon {d.tel}.",
                f"Numer zgłoszenia {w.client_number()}, model z {w.date('%d.%m.%Y')}.",
                f"pozdrawiam\n{a.lower}\ntel. {a.tel}",
            ),
            small(f"Od: {b.name()} <{b.mail}>\nDo: {a.name()} <{a.mail}>"),
            text(
                f"{a.first_name('voc')}, czy {d.name()} dostał(a) już zwrot? Przelew miał iść na "
                f"konto {d.account}. Daj znać {b.first_name('dat')} albo mnie.",
                f"{b.initial}",
            ),
        ),
    )


def referral_tuning(w: World) -> Draft:
    a, doctor = w.person(), w.person()
    return Draft(
        header=f"{w.hospital()}, Oddział Kardiologii",
        footer=f"Pacjent: {a.register}, PESEL {a.national_id}",
        blocks=(
            title("Skierowanie do poradni specjalistycznej"),
            table(
                [
                    ["Dane", "Wartość"],
                    ["Imię i nazwisko", a.name()],
                    ["PESEL", a.national_id],
                    ["Data urodzenia", a.birth("%d.%m.%Y")],
                    ["Adres", a.address],
                    ["Telefon", a.tel],
                ],
                [0.35, 0.65],
            ),
            text(
                f"Proszę o konsultację {a.name('gen')} z powodu nawracających zawrotów głowy. "
                f"Leczenie rozpoczęto {w.date()}, ostatnie badanie EKG wykonano {w.date()}.",
                f"U {a.last_name('gen')} nie stwierdzono uczuleń na leki. Numer badania "
                f"{w.order_number()}.",
                f"Lekarz kierujący: dr n. med. {doctor.name()}\nKontakt: {doctor.mail}",
            ),
        ),
    )


def ticket_tuning(w: World) -> Draft:
    a, agent = w.person(), w.person()
    return Draft(
        footer=f"Zgłoszenie przydzielone: {agent.lower}",
        blocks=(
            title(f"Zgłoszenie {w.client_number()}"),
            table(
                [
                    ["Pole", "Treść"],
                    ["Klient", a.register],
                    ["E-mail", a.mail],
                    ["Telefon", a.tel],
                    ["Utworzono", w.date("%d.%m.%Y")],
                ],
                [0.3, 0.7],
            ),
            heading("Opis"),
            text(
                f"klient {a.lower} zgłasza, że nie może się zalogować. przelew z konta "
                f"{a.account} nie został zaksięgowany.",
                f"{agent.first_name()}: sprawdzone, oddzwonić do {a.name('gen')} na {a.tel}.",
                f"Paczka {w.parcel_number()} nadana z punktu {w.place()}.",
            ),
        ),
    )


def contract_tuning(w: World) -> Draft:
    a, b = w.person(), w.person()
    return Draft(
        header=f"Umowa nr {w.contract_number()}",
        footer=f"Najemca: {b.initial}",
        blocks=(
            title("Umowa najmu lokalu mieszkalnego"),
            text(
                f"zawarta w dniu {w.date()} pomiędzy {a.name('ins')}, zam. {a.address}, PESEL "
                f"{a.national_id}, zwaną/ym dalej Wynajmującym, a {b.name('ins')}, zam. "
                f"{b.address}, PESEL {b.national_id}, zwaną/ym dalej Najemcą.",
                f"§ 1. Czynsz w kwocie {w.amount(1500, 5000)} płatny jest do 10 dnia miesiąca na "
                f"rachunek {a.account}.",
                f"§ 2. Lokal znajduje się w pobliżu: {w.place()}. Kaucję wpłacono {w.date()}.",
                f"§ 3. Wypowiedzenie składa się {a.name('dat')} na adres {a.mail} albo telefonicznie "
                f"pod numerem {a.tel}.",
            ),
            text(f"Wynajmujący: {a.name()}\nNajemca: {b.name()}"),
        ),
    )


# ------------------------------------------------------------------ held-out part


def hr_test(w: World) -> Draft:
    a, b, hr, c = w.person(), w.person(), w.person(), w.company()
    return Draft(
        header=f"{c.name}, {c.address}, tel. {c.phone}",
        footer=f"Akta osobowe: {a.register}",
        blocks=(
            right(w.date()),
            title("Świadectwo pracy"),
            text(
                f"Zaświadcza się, że {a.name()}, ur. {a.birth('%d.%m.%Y')} r., nr PESEL "
                f"{a.national_id}, {w.pick(['zamieszkały(a)', 'zam.'])} {a.address}, był(a) "
                f"zatrudniony(a) od {w.date('%d.%m.%Y')} r. do {w.date('%d.%m.%Y')} r. na "
                f"stanowisku {w.pick(['magazyniera', 'księgowej', 'kierowcy', 'analityka danych'])}.",
                f"W okresie zatrudnienia bezpośrednim przełożonym {a.name('gen')} był(a) {b.name()}. "
                f"Obowiązki po {a.last_name('ins')} przejmie zespół w oddziale przy: {w.place()}.",
                f"Należność za niewykorzystany urlop, {w.amount(300, 2500)}, zostanie wypłacona "
                f"na rachunek {a.account} do dnia {w.date()}.",
                f"Pytania prosimy kierować do {hr.name('gen')} ({hr.mail}, wew. "
                f"{w.rng.randint(100, 999)}) lub telefonicznie: {hr.tel}.",
            ),
            text(f"Sporządziła/sporządził\n{hr.name()}"),
            small(f"Otrzymują: 1) {a.name()} 2) a/a, sprawa {w.order_number()}"),
        ),
    )


def invoice_test(w: World) -> Draft:
    a, receiver, c = w.person(), w.person(), w.company()
    rows = [
        [str(i), name, str(w.rng.randint(1, 5)), w.amount()]
        for i, name in enumerate(
            w.rng.sample(
                [
                    "Projekt ogrodu",
                    "Sadzonki",
                    "Transport",
                    "Nawadnianie",
                    "Montaż altany",
                ],
                3,
            ),
            start=1,
        )
    ]
    return Draft(
        header=f"{c.name}    {c.mail}",
        footer=f"Numer klienta {w.client_number()}. Dziękujemy za zakupy.",
        blocks=(
            title(f"FAKTURA VAT {w.contract_number()}"),
            table(
                [
                    ["Sprzedawca", "Nabywca"],
                    [
                        f"{c.name}\n{c.address}\nNIP {c.tax_id}",
                        f"Usługi {w.pick(['Remontowe', 'Fotograficzne', 'Księgowe'])} {a.name()}\n"
                        f"{a.address_lines}\nNIP {a.tax_id}",
                    ],
                ],
                [0.5, 0.5],
            ),
            text(f"Wystawiono w dniu {w.date()}, sprzedaż z dnia {w.date('%Y-%m-%d')}."),
            table([["Lp.", "Nazwa", "Szt.", "Brutto"], *rows], [0.1, 0.5, 0.15, 0.25]),
            text(
                f"Forma płatności: karta {a.payment_card}. Ewentualny zwrot nastąpi na rachunek "
                f"{a.account}.",
                f"Fakturę odebrała/odebrał: {receiver.name()}, upoważniona/y przez "
                f"{a.name('acc')}. Kopię wysłano na {a.mail}.",
                f"List przewozowy {w.parcel_number()}.",
            ),
        ),
    )


def thread_test(w: World) -> Draft:
    a, b, d = w.person(), w.person(), w.person()
    c = w.company()
    return Draft(
        footer="Wydruk z programu pocztowego, strona 1",
        blocks=(
            title(w.pick(["Odp.: zwrot za kurs", "Odp.: zaliczka za pokój", "Odp.: wyjazd"])),
            small(f"{b.name()} <{b.mail}> napisał(a) {w.date('%d.%m.%Y')} o 17:42:"),
            text(
                f"Dzień dobry, Pani/Panie {a.first_name('voc')},",
                f"proszę przekazać {d.name('dat')}, że zwrot {w.amount(50, 900)} wyślemy na numer "
                f"konta {d.account}. Jeżeli {d.last_name()} woli gotówkę, zapraszam do biura "
                f"{c.name}, to zaraz obok: {w.place()}.",
                f"Z {d.name('ins')} widziałam się ostatnio w {w.pick(['marcu', 'maju'])}, od tamtej "
                f"pory mam tylko stary numer {d.tel}.",
                f"{b.first_name()} {w.pick(['z księgowości', 'z recepcji'])}\nkom. {b.tel}",
            ),
            small(f"W dniu {w.date('%d.%m.%Y')} {a.name()} <{a.mail}> napisał(a):"),
            text(
                f"hej, tu {a.lower}. pisze w sprawie {d.first_name('gen')}, bo {d.lower} nie ma "
                f"dostepu do maila. adres do korespondencji bez zmian: {d.address}.",
                f"dzieki i do uslyszenia\n{a.first_name()}",
            ),
        ),
    )


def referral_test(w: World) -> Draft:
    a, doctor, other = w.person(), w.person(), w.person()
    return Draft(
        header=f"{w.hospital()}    Pracownia Diagnostyki Obrazowej",
        footer=f"{a.register}    {a.national_id}    str. 1",
        blocks=(
            right(f"{w.town()}, dnia {w.date('%d.%m.%Y')}"),
            title("Karta informacyjna i skierowanie na badanie"),
            text(
                f"Pacjent(ka): {a.name()}, urodzony(a) {a.birth('%d %m %Y')}, PESEL: "
                f"{a.national_id}\nMiejsce zamieszkania: {a.address}\nOsoba upoważniona do "
                f"informacji: {other.name()}, tel. {other.tel}"
            ),
            heading("Rozpoznanie"),
            text(
                f"Stan po zabiegu z {w.date()}. {a.last_name()} zgłasza ból kolana prawego, bez "
                f"gorączki. Zleca się rezonans magnetyczny, zlecenie nr {w.order_number()}.",
                f"O terminie badania należy powiadomić {a.name('acc')} telefonicznie ({a.tel}) "
                f"lub mailowo: {a.mail}. Wyniki można wydać {other.name('dat')}.",
            ),
            text(f"lek. {doctor.name()}\nspecjalista ortopeda"),
        ),
    )


def ticket_test(w: World) -> Draft:
    a, agent, other = w.person(), w.person(), w.person()
    return Draft(
        header=f"Centrum obsługi klienta, sprawa {w.order_number()}",
        blocks=(
            title("Historia zgłoszenia"),
            table(
                [
                    ["Data", "Kto", "Notatka"],
                    [
                        w.date("%d.%m.%Y"),
                        agent.initial,
                        f"Telefon od: {a.name()}, {a.tel}",
                    ],
                    [
                        w.date("%d.%m.%Y"),
                        agent.initial,
                        f"Weryfikacja: ur. {a.birth('%d.%m.%Y')}",
                    ],
                    [w.date("%d.%m.%Y"), other.initial, f"Zmiana adresu: {a.address}"],
                    [w.date("%d.%m.%Y"), other.initial, f"Nowy e-mail: {a.mail}"],
                ],
                [0.18, 0.24, 0.58],
            ),
            text(
                f"podsumowanie: {a.lower} reklamuje podwójne obciążenie karty {a.payment_card}. "
                f"kwota {w.amount()} do zwrotu, nr reklamacji {w.client_number()}.",
                f"{other.first_name()} przekazuje sprawę {agent.name('dat')}; kontakt z "
                f"{a.last_name('ins')} po godz. 16.",
                f"Przesyłka zwrotna: {w.parcel_number()}, odbiór {w.place()}.",
            ),
        ),
    )


def contract_test(w: World) -> Draft:
    a, b, witness, c = w.person(), w.person(), w.person(), w.company()
    return Draft(
        header=f"Umowa zlecenia {w.contract_number()}",
        footer=f"Parafy: {a.initial}, {b.initial}",
        blocks=(
            title("Umowa zlecenia"),
            text(
                f"W dniu {w.date()} w miejscowości {w.town()} {c.name}, NIP {c.tax_id}, "
                f"reprezentowana przez {a.name('acc')}, zwana Zleceniodawcą, oraz {b.name()}, "
                f"legitymująca/y się numerem PESEL {b.national_id}, adres: {b.address}, zwana/y "
                f"Zleceniobiorcą, zawierają umowę następującej treści.",
                "1. Zleceniobiorca wykona inwentaryzację magazynu w terminie do "
                f"{w.date('%d.%m.%Y')}.",
                f"2. Wynagrodzenie w wysokości {w.amount(900, 7000)} zostanie przelane na konto "
                f"{b.account} prowadzone dla {b.name('gen')}.",
                f"3. Zleceniobiorca prowadzi działalność pod numerem NIP {b.tax_id}.",
                f"4. Osobą do kontaktu jest {witness.name()}, {witness.mail}, tel. {witness.tel}. "
                f"W razie nieobecności {witness.last_name('gen')} decyduje {a.name()}.",
            ),
            table(
                [
                    ["Zleceniodawca", "Zleceniobiorca"],
                    [f"\n{a.name()}", f"\n{b.name()}"],
                ],
                [0.5, 0.5],
            ),
        ),
    )


TUNING: dict[str, Callable[[World], Draft]] = {
    "hr-letter": hr_tuning,
    "invoice": invoice_tuning,
    "e-mail-thread": thread_tuning,
    "medical-referral": referral_tuning,
    "support-ticket": ticket_tuning,
    "contract": contract_tuning,
}
TEST: dict[str, Callable[[World], Draft]] = {
    "hr-letter": hr_test,
    "invoice": invoice_test,
    "e-mail-thread": thread_test,
    "medical-referral": referral_test,
    "support-ticket": ticket_test,
    "contract": contract_test,
}
