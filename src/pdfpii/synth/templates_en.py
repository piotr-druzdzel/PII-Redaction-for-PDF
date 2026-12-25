"""English documents. `TUNING` and `TEST` hold different templates of the same six types."""

from __future__ import annotations

from collections.abc import Callable

from pdfpii.synth.world import Draft, World, heading, right, small, table, text, title

# ------------------------------------------------------------------ tuning part


def hr_tuning(w: World) -> Draft:
    a, boss, c = w.person(), w.person(), w.company()
    return Draft(
        header=f"{c.name}    {c.address}",
        footer=f"Your contact: {boss.name()}, {boss.tel}",
        blocks=(
            right(w.date()),
            text(f"{a.name()}\n{a.address_lines}"),
            title("Your new contract of employment"),
            text(
                f"Dear {a.first_name()},",
                f"We are pleased to confirm that your working hours change on {w.date()}. The "
                f"agreement {w.contract_number()} stays in force. Your salary of "
                f"{w.amount(2000, 5000)} a month will be paid into {a.account}.",
                f"Please check your details: date of birth {a.birth('%d/%m/%Y')}, e-mail {a.mail}, "
                f"PESEL number {a.national_id} from your time in our Warsaw office.",
                f"The induction takes place at {w.place()}. {boss.name()} remains your manager.",
            ),
            text(f"Yours sincerely\n{boss.name()}\nHuman Resources"),
        ),
    )


def invoice_tuning(w: World) -> Draft:
    a, c = w.person(), w.company()
    return Draft(
        footer=f"{c.name}, account {c.account}",
        blocks=(
            title(f"Invoice {w.contract_number()}"),
            text(
                f"Invoice date: {w.date('%d/%m/%Y')}\nDue date: {w.date('%d/%m/%Y')}\n"
                f"Order number: {w.order_number()}"
            ),
            heading("Bill to"),
            text(f"{a.name()}\n{a.address_lines}\nPhone: {a.tel}\n{a.mail}"),
            table(
                [
                    ["No.", "Item", "Qty", "Amount"],
                    ["1", "Boiler service", "1", w.amount()],
                    ["2", "Replacement filters", "3", w.amount()],
                    ["3", "Call-out charge", "1", w.amount()],
                ],
                [0.1, 0.5, 0.15, 0.25],
            ),
            text(
                f"Paid by card {a.payment_card}. Parcel {w.parcel_number()}.",
                f"Goods received by: {a.initial}",
            ),
        ),
    )


def thread_tuning(w: World) -> Draft:
    a, b, d = w.person(), w.person(), w.person()
    return Draft(
        blocks=(
            title("Re: broken display"),
            small(
                f"From: {a.name()} <{a.mail}>\nTo: {b.name()} <{b.mail}>\n"
                f"Sent: {w.date('%Y-%m-%d')} 09:14"
            ),
            text(
                f"Hi {b.first_name()},",
                f"I spoke to {d.name()} yesterday. The display has to be collected in person from "
                f"{d.last_name()}, at {d.address}, phone {d.tel}.",
                f"The case number is {w.client_number()}, purchased on {w.date('%d/%m/%Y')}.",
                f"thanks\n{a.lower}\ntel {a.tel}",
            ),
            small(f"From: {b.name()} <{b.mail}>\nTo: {a.name()} <{a.mail}>"),
            text(
                f"{a.first_name()}, has {d.name()} got the refund yet? It should have gone to "
                f"{d.account}. Let {b.first_name()} know, or me.",
                f"{b.initial}",
            ),
        ),
    )


def referral_tuning(w: World) -> Draft:
    a, doctor = w.person(), w.person()
    return Draft(
        header=f"{w.hospital()}, Cardiology",
        footer=f"Patient: {a.register}",
        blocks=(
            title("Referral to a specialist clinic"),
            table(
                [
                    ["Field", "Value"],
                    ["Full name", a.name()],
                    ["Date of birth", a.birth("%d/%m/%Y")],
                    ["Address", a.address],
                    ["Phone", a.tel],
                ],
                [0.35, 0.65],
            ),
            text(
                f"Please see {a.name()} for recurring dizziness. Treatment began on {w.date()}, "
                f"and the last ECG was recorded on {w.date()}.",
                f"{a.last_name()} has no known allergies. Sample number {w.order_number()}.",
                f"Referring doctor: Dr {doctor.name()}\nContact: {doctor.mail}",
            ),
        ),
    )


def ticket_tuning(w: World) -> Draft:
    a, agent = w.person(), w.person()
    return Draft(
        footer=f"Assigned to: {agent.lower}",
        blocks=(
            title(f"Ticket {w.client_number()}"),
            table(
                [
                    ["Field", "Content"],
                    ["Customer", a.register],
                    ["E-mail", a.mail],
                    ["Phone", a.tel],
                    ["Created", w.date("%d/%m/%Y")],
                ],
                [0.3, 0.7],
            ),
            heading("Description"),
            text(
                f"customer {a.lower} cannot log in. the transfer from {a.account} has not been "
                "booked.",
                f"{agent.first_name()}: checked, call {a.name()} back on {a.tel}.",
                f"Parcel {w.parcel_number()} was posted near {w.place()}.",
            ),
        ),
    )


def contract_tuning(w: World) -> Draft:
    a, b = w.person(), w.person()
    return Draft(
        header=f"Agreement no. {w.contract_number()}",
        footer=f"Tenant: {b.initial}",
        blocks=(
            title("Residential tenancy agreement"),
            text(
                f"made on {w.date()} between {a.name()} of {a.address} (the Landlord) and "
                f"{b.name()} of {b.address} (the Tenant).",
                f"1. The rent of {w.amount(700, 2500)} is due on the tenth day of each month and "
                f"is paid into {a.account}.",
                f"2. The property is close to {w.place()}. The deposit was received on {w.date()}.",
                f"3. Notice may be given to {a.name()} at {a.mail} or by phone on {a.tel}.",
            ),
            text(f"Landlord: {a.name()}\nTenant: {b.name()}"),
        ),
    )


# ------------------------------------------------------------------ held-out part


def hr_test(w: World) -> Draft:
    a, b, hr, c = w.person(), w.person(), w.person(), w.company()
    return Draft(
        header=f"{c.name}, {c.address}, {c.phone}",
        footer=f"Personnel file: {a.register}",
        blocks=(
            right(w.date()),
            title("Statement of employment"),
            text(
                f"This is to certify that {a.name()}, born {a.birth('%d %B %Y')}, "
                f"{w.pick(['residing at', 'of'])} {a.address}, was employed by us from "
                f"{w.date('%d/%m/%Y')} to {w.date('%d/%m/%Y')} as a "
                f"{w.pick(['warehouse operative', 'bookkeeper', 'driver', 'data analyst'])}.",
                f"During this time {a.last_name()} reported to {b.name()}. {a.name()}'s duties "
                f"will be taken over by the team near {w.place()}.",
                f"Outstanding holiday pay of {w.amount(100, 900)} will be transferred to "
                f"{a.account} by {w.date()}. Earlier employment in Poland is on record under "
                f"PESEL {a.national_id}.",
                f"Questions may be sent to {hr.name()} ({hr.mail}, ext. {w.rng.randint(100, 999)}) "
                f"or by phone: {hr.tel}.",
            ),
            text(f"Prepared by\n{hr.name()}"),
            small(f"Copies: 1) {a.name()} 2) file, case {w.order_number()}"),
        ),
    )


def invoice_test(w: World) -> Draft:
    a, receiver, c = w.person(), w.person(), w.company()
    rows = [
        [str(i), name, str(w.rng.randint(1, 5)), w.amount()]
        for i, name in enumerate(
            w.rng.sample(["Garden design", "Seedlings", "Delivery", "Irrigation", "Pergola"], 3),
            start=1,
        )
    ]
    return Draft(
        header=f"{c.name}    {c.mail}",
        footer=f"Customer number {w.client_number()}. Thank you for your order.",
        blocks=(
            title(f"TAX INVOICE {w.contract_number()}"),
            table(
                [
                    ["Seller", "Customer"],
                    [
                        f"{c.name}\n{c.address}",
                        f"{a.name()} trading as {w.pick(['Repairs', 'Photography', 'Catering'])}\n"
                        f"{a.address_lines}",
                    ],
                ],
                [0.5, 0.5],
            ),
            text(f"Issued on {w.date()}, supplied on {w.date('%Y-%m-%d')}."),
            table([["No.", "Description", "Pcs", "Gross"], *rows], [0.1, 0.5, 0.15, 0.25]),
            text(
                f"Payment method: card {a.payment_card}. Any refund goes to {a.account}.",
                f"Collected by {receiver.name()} on behalf of {a.last_name()}. A copy was sent to "
                f"{a.mail}.",
                f"Consignment note {w.parcel_number()}.",
            ),
        ),
    )


def thread_test(w: World) -> Draft:
    a, b, d = w.person(), w.person(), w.person()
    c = w.company()
    return Draft(
        footer="Printed from the mail client, page 1",
        blocks=(
            title(w.pick(["RE: course refund", "RE: deposit for the room", "RE: the trip"])),
            small(f"On {w.date('%d/%m/%Y')} at 17:42 {b.name()} <{b.mail}> wrote:"),
            text(
                f"Good afternoon {a.first_name()},",
                f"could you tell {d.name()} that the refund of {w.amount(50, 900)} will go to "
                f"account {d.account}? If {d.last_name()} prefers cash, our office at {c.name} is "
                f"right next to {w.place()}.",
                f"I last met {d.first_name()} in {w.pick(['March', 'May'])} and only have an old "
                f"number, {d.tel}.",
                f"{b.first_name()} {w.pick(['from accounts', 'from reception'])}\nmob. {b.tel}",
            ),
            small(f"On {w.date('%d/%m/%Y')} {a.name()} <{a.mail}> wrote:"),
            text(
                f"hi, it's {a.lower} here. writing for {d.first_name()} because {d.lower} is "
                f"locked out of the mailbox. the postal address is still {d.address}.",
                f"cheers\n{a.first_name()}",
            ),
        ),
    )


def referral_test(w: World) -> Draft:
    a, doctor, other = w.person(), w.person(), w.person()
    return Draft(
        header=f"{w.hospital()}    Diagnostic Imaging",
        footer=f"{a.register}    {a.birth('%d/%m/%Y')}    page 1",
        blocks=(
            right(f"{w.town()}, {w.date('%d/%m/%Y')}"),
            title("Discharge note and imaging request"),
            text(
                f"Patient: {a.name()}, DOB {a.birth('%d/%m/%Y')}\nHome address: {a.address}\n"
                f"Next of kin: {other.name()}, {other.tel}"
            ),
            heading("Findings"),
            text(
                f"Seen after the procedure of {w.date()}. {a.last_name()} reports pain in the "
                f"right knee without fever. An MRI scan is requested, request {w.order_number()}.",
                f"Please inform {a.name()} of the appointment by phone ({a.tel}) or by e-mail: "
                f"{a.mail}. Results may be released to {other.first_name()} as well.",
            ),
            text(f"Dr {doctor.name()}\nconsultant in orthopaedics"),
        ),
    )


def ticket_test(w: World) -> Draft:
    a, agent, other = w.person(), w.person(), w.person()
    return Draft(
        header=f"Customer service centre, case {w.order_number()}",
        blocks=(
            title("Ticket history"),
            table(
                [
                    ["Date", "Agent", "Note"],
                    [
                        w.date("%d/%m/%Y"),
                        agent.initial,
                        f"Call from {a.name()}, {a.tel}",
                    ],
                    [
                        w.date("%d/%m/%Y"),
                        agent.initial,
                        f"Identity: born {a.birth('%d/%m/%Y')}",
                    ],
                    [
                        w.date("%d/%m/%Y"),
                        other.initial,
                        f"Change of address: {a.address}",
                    ],
                    [w.date("%d/%m/%Y"), other.initial, f"New e-mail: {a.mail}"],
                ],
                [0.18, 0.24, 0.58],
            ),
            text(
                f"summary: {a.lower} disputes a double charge on card {a.payment_card}. "
                f"{w.amount()} to be refunded, complaint {w.client_number()}.",
                f"{other.first_name()} hands the case over to {agent.name()}; call {a.last_name()} "
                "after 4 pm.",
                f"Return parcel: {w.parcel_number()}, drop-off point {w.place()}.",
            ),
        ),
    )


def contract_test(w: World) -> Draft:
    a, b, witness, c = w.person(), w.person(), w.person(), w.company()
    return Draft(
        header=f"Service agreement {w.contract_number()}",
        footer=f"Initialled: {a.initial}, {b.initial}",
        blocks=(
            title("Service agreement"),
            text(
                f"On {w.date()} in {w.town()}, {c.name}, represented by {a.name()} (the Client), "
                f"and {b.name()}, born on {b.birth('%d %B %Y')}, address: {b.address} (the "
                "Contractor), agree as follows.",
                f"1. The Contractor takes stock of the warehouse by {w.date('%d/%m/%Y')}.",
                f"2. The fee of {w.amount(400, 3000)} is transferred to {b.account}, held by "
                f"{b.name()}.",
                f"3. The Contractor is registered for tax in Poland, NIP {b.tax_id}.",
                f"4. The contact person is {witness.name()}, {witness.mail}, phone {witness.tel}. "
                f"In the absence of {witness.last_name()}, {a.name()} decides.",
            ),
            table(
                [["Client", "Contractor"], [f"\n{a.name()}", f"\n{b.name()}"]],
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
