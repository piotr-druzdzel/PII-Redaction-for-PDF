# PII Redaction for PDF: find personal data, then really remove it

[![CI](https://github.com/piotr-druzdzel/PII-Redaction-for-PDF/actions/workflows/ci.yml/badge.svg)](https://github.com/piotr-druzdzel/PII-Redaction-for-PDF/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)

**`pdfpii` finds names, addresses, contacts and identifiers in English and Polish PDF files and deletes them from the file, on your own machine. It is built on open models (GLiNER, GLiNER2, OpenAI Privacy Filter, DeTars), Presidio and rules with checksums. The six detectors and two combinations of them are measured against each other, so you can see what each one misses.**

![An invented invoice three times: as it is, with names, addresses, contacts and identifiers marked in the colour of their type, and with black boxes in their place.](images/hero.png)

## In short

- **A black box is not a redaction.** Drawn over a name, it leaves every character in the file, and copy and paste brings the name back. `pdfpii redact` deletes the characters and then tries to read them again. If it still can, it stops with an error and writes no file.
- **Every tool alone has a blind spot.** On 144 test documents with 1,968 pieces of personal data, the five model-based tools leave between 4.2% and 22.3% of them readable, at least in part.
- **Rules and a model together leave 2.9%** (95% interval 0.8 to 5.5) and hide 0.5% of the ordinary text. Rules are exact for numbers with a checksum, models are good at names and addresses.
- **The biggest step is reading the document as a whole.** Once a full name is found, hiding its parts everywhere, in every grammatical case, cuts the leaks from 22.4% to 2.9%.
- **The best tool for letters is a poor one for laws.** In an EU regulation that names two people, the default hides 7.9% and 5.0% of the ordinary text (English and Polish), OpenAI Privacy Filter 0.0% and 0.0%.

**No detector guarantees anonymity.** Something always slips through, so a person has to read the result before it is passed on. This project is a technical aid, not legal advice on the GDPR.

## Which tool when

| Your documents | Use | Why |
|:--|:--|:--|
| Letters, invoices, tickets, contracts | the default, `hybrid` | Leaves 2.9% of the items, hides 0.5% of the ordinary text |
| The same, and a leak is worse than lost text | `--detector hybrid-gliner2` | Leaves 0.8%, hides 3.2% |
| Laws and similar prose with few people | `--detector privacy-filter` for English, `detars` for Polish | Hide 0.0% and 0.6% of a law by mistake, but leave 21.0% and 9.7% of the items in letters |
| Only numbers matter: PESEL, NIP, IBAN, cards, phones, e-mail | `--detector rules` | No model and no download; blind for names and addresses |
| The text is needed afterwards, for analysis or a language model | `--style pseudonym` | `[PERSON_1]` stays the same person throughout the document |
| Scans | text recognition first | `pdfpii` reads text, not pictures, and refuses pages without text |

## Findings

### 1. A black box hides nothing

![Left: the same medical note with drawn boxes and after pdfpii; both look alike. Right: what copy and paste gives. Under the drawn boxes the name, address, phone number and date of birth are all still there; after pdfpii they are gone.](images/black-boxes.png)

The two documents on the left look the same. In the upper one the boxes were drawn on top, and the text of the file has not changed by a single character. In the lower one the characters are deleted. Text also hides where nobody looks: in metadata, comments, form fields, bookmarks, links, attachments, hidden layers, white text and beside the edge of the paper. `pdfpii` empties or redacts all of these, and [the tests](tests/test_redact.py) put a value into each of them and look for it afterwards. `pdfpii check` looks for text under dark boxes in any PDF file.

### 2. Every tool alone has a blind spot

![Heatmap of leaks per detector and type of data. Rules miss all names and addresses but none of the numbers; Presidio misses 99% of the addresses, GLiNER 67% of the IBANs, GLiNER2 57% of the PESEL numbers; the hybrid misses only names, 5.0%.](images/leaks-by-type.png)

An item counts as leaked if a single letter or digit of it stays readable. Presidio finds places but not whole street addresses, GLiNER overlooks most IBANs and GLiNER2 most PESEL numbers. OpenAI Privacy Filter and Presidio do not tell a date of birth from any other date, so the tuning switched dates off for them. These gaps hardly overlap with those of the rules, and that is why the combination works.

| Detector | Items left readable (95% interval) | Ordinary text hidden (95% interval) | Look-alikes hidden | Seconds per page |
|:--|--:|--:|--:|--:|
| Rules with checksums | 66.5% (63.4 to 69.0) | 0.0% (0.0 to 0.0) | 0% | under 0.01 |
| Presidio + spaCy | 22.3% (17.1 to 27.8) | 4.8% (3.3 to 6.4) | 21% | 0.01 |
| OpenAI Privacy Filter | 21.0% (16.9 to 25.9) | 10.8% (7.8 to 13.6) | 32% | 0.30 |
| GLiNER multi PII | 17.9% (13.0 to 23.2) | 3.0% (2.0 to 4.2) | 11% | 0.12 |
| DeTars-PII | 9.7% (5.6 to 13.8) | 12.9% (8.2 to 17.7) | 34% | 0.12 |
| GLiNER2-PII | 4.2% (1.9 to 6.9) | 8.5% (5.4 to 11.7) | 45% | 0.12 |
| **Hybrid (GLiNER), the default** | **2.9% (0.8 to 5.5)** | **0.5% (0.2 to 0.7)** | **2%** | **0.11** |
| Hybrid (GLiNER2) | 0.8% (0.1 to 1.8) | 3.2% (1.9 to 4.5) | 19% | 0.12 |

*144 held-out documents. Look-alikes: 864 pieces of text that resemble personal data, such as order numbers, dates, and names of companies and places. Time: on the processor of a laptop (Apple M5 Pro, four threads), without loading the model.*

### 3. The hybrids leak least and hide little

![Leaks against ordinary text hidden, for all thresholds. The two hybrids are at the bottom left, the models alone above them or far to the right.](images/leak-against-over-redaction.png)

A detector can always leak less by hiding more, so one number is not enough. The lines show every threshold, the dots the one that was chosen on separate tuning documents. No model alone gets down to the leaks of the default without hiding at least 10.1% of the ordinary text. At the chosen settings the default leaks less than every model alone. Only the difference to GLiNER2-PII is within the noise (+1.2 points, -2.4 to +4.9), and that model hides 8.5% of the ordinary text. The hybrid with GLiNER2 leaks even less than the default (-2.1 points, -4.2 to -0.2) and hides more: 3.2%, against 0.5%. The default is the one that won on the tuning documents.

### 4. The biggest step is reading the document as a whole

![Bars: GLiNER alone leaves 33.2%, with rules 23.0%, with repeated values 22.4%, with parts of full names 2.9%.](images/layers.png)

Models are good at `Jan Kowalski` and bad at `Dear Jan`, at a lone surname or at `J. Kowalski`. So the hybrid collects the full names first and then hides their parts wherever they occur. For Polish it compares stems, because `Kowalski` also appears as `Kowalskiemu` and `Marek` as `Markiem`. This needs the full name somewhere in the document: 31 of the 58 items that still leak belong to people who are never named in full.

### 5. A legal text needs another tool

![Bars: ordinary text hidden in the Digital Services Act, by detector and language. The default hides most in English, GLiNER most in Polish; rules and OpenAI Privacy Filter hide almost nothing.](images/public-document.png)

The Digital Services Act has 102 pages, and the only people in it are its two signatories. GLiNER takes "Commission", "Member States" or "recipient of the service" for people, and the hybrid repeats the mistake throughout the document: 7.9% and 5.0% of the ordinary text disappear from the English and the Polish edition. OpenAI Privacy Filter hides 0.0% and 0.0%. In English it finds both signatories, in Polish neither of them; DeTars-PII finds them in both languages and hides 0.5% and 0.6%. A test on letters alone would not have shown any of this.

### 6. Pseudonyms keep the text usable

![A Polish e-mail thread before and after: every person, address and number is replaced by a coloured label such as PERSON_1, and the same person has the same label in every grammatical case.](images/pseudonyms.png)

With `--style pseudonym` a reader, or a language model, can still follow who did what to whom. The labels are not stored anywhere, so nothing leads back from them to the names. Under the GDPR, a text with pseudonyms can still be personal data: the story itself may give a person away.

## Method

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 260, "minNodeWidth": 50, "rankSpacing": 30, "nodeSpacing": 30, "diagramPadding": 10}}}%%
flowchart LR
    A["PDF file<br/>read all text,<br/>hidden layers,<br/>forms, comments"] --> B["Rules: patterns<br/>and checksums"]
    A --> C["Model: names,<br/>addresses, dates<br/>of birth"]
    B --> D["Merge, then find<br/>repeated values<br/>and parts of<br/>full names"]
    C --> D
    D --> E["Delete characters<br/>and pixels, strip<br/>metadata and<br/>attachments"]
    E --> F{"Can two<br/>libraries still<br/>read a value?"}
    F -- no --> G["Redacted PDF<br/>for a person<br/>to read"]
    F -- yes --> H["Error, no file"]
    G & H ~~~ pad["...................."]:::pad
    classDef pad fill:none,stroke:none,color:transparent
```

| | |
|:---|:---|
| Documents | Synthetic letters, invoices, e-mail threads, medical referrals, support tickets and contracts in English and Polish, one page each. 60 tuning and 144 test documents come from different templates. |
| Personal data | 1,968 items in the test part: 1,152 names, 144 addresses, 168 e-mail addresses, 168 phone numbers, 96 dates of birth, 60 PESEL and 36 NIP numbers, 96 IBANs and 48 card numbers. Their exact positions are known, because the documents are generated. |
| Hard cases | Names that are also words (`May`, `Wrona`), Polish case forms, lowercase and uppercase names, initials, values broken across lines and tables, and look-alikes such as order numbers. |
| Tuning | 920 combinations of labels, line joining and threshold on the tuning part only. The chosen one minimises the share of personal characters leaked plus the share of ordinary characters hidden. The models themselves are used as published. |
| Spreading | Every found value is hidden wherever it occurs again, and so are the parts of full names. A name spreads only with its capital letters: in a trial on the GDPR, words like "controller" were taken for people and spread through the whole text. The law of finding 5 was not used for any choice. |
| Neutral text | The contact data of a company is neither personal data nor a mistake if hidden. |
| Uncertainty | 95% bootstrap intervals from 2,000 samples. Templates are drawn first and documents within them, because documents of one template resemble each other. |
| Redaction | [PyMuPDF](https://pymupdf.readthedocs.io/) deletes the characters, [PDFium](https://pypi.org/project/pypdfium2/) reads the result as a second opinion, and the raw objects of the file are searched as well. |

The models, each pinned to one commit and downloaded once from Hugging Face or GitHub:

| Detector | Model | Languages on its model card | Licence |
|:--|:--|:--|:--|
| `presidio` | [Presidio](https://github.com/data-privacy-stack/presidio) with spaCy [`en_core_web_lg`](https://huggingface.co/spacy/en_core_web_lg) and [`pl_core_news_lg`](https://huggingface.co/spacy/pl_core_news_lg) | English, Polish | MIT; the Polish pipeline GPL-3.0 |
| `gliner` | [`urchade/gliner_multi_pii-v1`](https://huggingface.co/urchade/gliner_multi_pii-v1) | six, without Polish | Apache-2.0 |
| `gliner2` | [`fastino/gliner2-privacy-filter-PII-multi`](https://huggingface.co/fastino/gliner2-privacy-filter-PII-multi) | seven, without Polish | Apache-2.0 |
| `privacy-filter` | [`openai/privacy-filter`](https://huggingface.co/openai/privacy-filter) | primarily English | Apache-2.0 |
| `detars` | [`DeTars/DeTars-PII`](https://huggingface.co/DeTars/DeTars-PII), its multilingual GLiNER2 checkpoint without the vendor's own runtime | 27, with Polish | Apache-2.0 |

## Limits

- **The documents are invented by one author.** Twelve test templates are few, and the rules were written by the same hand as the templates. The default leaves 0.1% on the tuning templates and 2.9% on the test templates; expect real documents to be harder still. Measure on a sample of your own before you rely on any of this.
- **The test part was seen once before the final version.** Two corrections came after that: the patterns for e-mail addresses and phone numbers, whose errors also showed on the tuning part, and the rule that a name spreads only with its capital letters, which came from the trial on the GDPR. The share of leaked items stayed the same, and a little less ordinary text is hidden.
- **Presidio is a toolkit.** It is measured with the recognisers it ships with. With recognisers of your own it can do what the hybrid does. Its phone recogniser was relaxed so that it accepts the reserved numbers of this benchmark.
- **Reserved numbers can look odd to a model.** An IBAN with a placeholder for the bank or a PESEL number from the 23rd century is not what models were trained on, so they may do better on real ones. The rules check only the form and the checksum.
- **A box still shows how long a value was.** For a short list of candidates that can be enough to guess. Labels and pseudonyms do not remove this hint, because the layout stays.
- **Pictures are not read.** Pages without text are refused. A photo or a signature on a page with text stays, and so does text that was converted to outlines.
- **Context is not personal data for a detector.** A job title, a diagnosis or a unique event can identify someone without any name.

## Data

All people are invented: names, streets and towns are combined at random from lists and by [Faker](https://pypi.org/project/Faker/), so any resemblance to a real person is a coincidence. The numbers pass their checksums but come from ranges that are not issued to anyone: PESEL numbers have the century code for births from 2200 to 2299, NIP numbers a prefix that the schemas of the Polish Ministry of Finance reject, and IBANs a placeholder instead of a bank code. Card numbers are the published test numbers of payment companies, British phone numbers are [reserved by Ofcom for drama](https://www.ofcom.org.uk/phones-and-broadband/phone-numbers/numbers-for-drama), Polish ones start with the unassigned area code 99, and e-mail addresses use the reserved `example` domains.

The long document of finding 5 is [Regulation (EU) 2022/2065, the Digital Services Act](https://eur-lex.europa.eu/eli/reg/2022/2065/oj), © European Union. It is not part of this repository: [`scripts/public_document.py`](scripts/public_document.py) downloads the English and the Polish edition from the Publications Office, checks them against their SHA-256 checksums and keeps them in `data/`, which git ignores. The results contain counts, no text. EU legal documents may be reused under [Commission Decision 2011/833/EU](https://eur-lex.europa.eu/eli/dec/2011/833/oj).

## Run it

You need [uv](https://docs.astral.sh/uv/).

```bash
make setup                                  # rules only, no models
make sample                                 # twelve invented documents in data/sample
make models                                 # the model libraries

uv run pdfpii find data/sample/test-en-invoice-01.pdf --show
uv run pdfpii redact data/sample/test-en-invoice-01.pdf data/redacted.pdf
uv run pdfpii redact data/sample/test-pl-contract-01.pdf data/umowa.pdf --language pl --style pseudonym
uv run pdfpii check data/redacted.pdf
```

The first use of a model downloads its weights, 1.2 to 2.8 GB each. After that no connection is needed, and no text ever leaves the machine. `--detector rules` works without the models.

```bash
make ci           # lint, types and tests, no model needed
make benchmark    # tune, predict and score all detectors, about ten minutes
make public       # all detectors on the Digital Services Act
make figures      # draw the pictures again
```

The benchmark runs on a laptop, not in the CI. Its predictions are committed, and a test computes `results/benchmark.json` from them again. Another test checks that this page quotes the results correctly.

## Project structure

```
src/pdfpii/rules.py             patterns and checksums
src/pdfpii/detectors.py         all detectors behind one interface, and the hybrid
src/pdfpii/names.py             one person under many forms, Polish cases included
src/pdfpii/redact.py            deleting text for good, and the proof
src/pdfpii/metrics.py           leaks, over-redaction, bootstrap intervals
src/pdfpii/synth/               the generator of the synthetic documents
src/pdfpii/cli.py               find, redact, check, sample
scripts/benchmark.py            tuning, predictions, scores
scripts/public_document.py      over-redaction in a real law
scripts/figures.py              the pictures above
results/                        settings, predictions and the numbers quoted above
tests/                          every hiding place in a PDF, the rules, and this page
```

## License

The code is available under the MIT licence, see [`LICENSE`](LICENSE). It does not cover what the code uses:

- **PyMuPDF**, which reads and changes the PDF files, is licensed under the [GNU AGPL 3.0 or a commercial licence from Artifex](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright). If you distribute a program with it or offer it as a network service, the terms of the AGPL apply to the whole program, unless you buy the commercial licence.
- The spaCy pipeline **`pl_core_news_lg`** is licensed under the GNU GPL 3.0. Only `--detector presidio` uses it.
- The other models are not part of this repository and keep their own licences, see the table above.
- The Digital Services Act belongs to the European Union and is downloaded, not included.
