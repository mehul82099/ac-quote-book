# ac-quote-book

AC installation quotes are not comparable as quoted. "Installation Rs 999"
becomes a different number once the copper pipe run, the floor, the stand and
the gas top-up are priced. This keeps your flat's facts once (pipe run in
metres, floor), records each installer's quote as the parts it is made of,
and works out what each one actually costs for your flat. A quote that states
no pipe or floor rate is marked incomplete, because its total will grow.

Zero dependencies. Python 3.9+. Single file. Data lives in one JSON store
written with atomic replace.

## The itch

Razorpay's [Fix My Itch](https://razorpay.com/m/fix-my-itch/) initiative
lists (Home Services category, itch score 70.5, verified on the live page on
2026-12-12):

> Why do AC installation charges vary unpredictably?

That list is AI-curated from crowdsourced problems; inclusion is not proof of
market demand. This repo is one small take on one entry. It does not quote
anything, know local rates, or check an installer. It gives a household one
place to write down what each installer said, priced against the same flat,
so the cheapest headline is not mistaken for the cheapest job.

## What exists already

A dated look at the landscape (2026-12-12): a web search that day surfaced
brand price charters and service-charge pages (LG India's installation price
charter, Havells service charges, Daikin FAQs, a Samsung installation offer
document), a guide and an "AC installation charges checker" from Nexoforma, an
"AC Installation Cost Calculator India" from Studio Matrx, articles on the
hidden costs of buying an AC (Digit, Benchmark Sutra), a quote-check product
for AC and appliance work (GenuineRate), a "know what you should really pay"
site (FairPrice), and AC service marketplaces (NoBroker, TrueInstaller). By
their titles and descriptions these are rate guides, calculators, brand terms
or marketplaces. None of them was installed or tested for this note, so this
repo does not compare features. It makes no uniqueness claim. It differs only
in scope, as far as their descriptions go: free, offline, one file, no
account, no marketplace, and it prices several installers' quotes against the
one flat's pipe run and floor, including quotes that leave rates out.

## Install

Python 3.9 or newer. No dependencies, nothing to install:

```
curl -O https://raw.githubusercontent.com/mehul82099/ac-quote-book/main/ac_quote_book.py
python3 ac_quote_book.py --help
```

## Commands

Use `--file PATH` before the command to pick the store (default
`ac-quote-book.json` in the current folder). The store is created by the first
command that writes.

| Command | What it does |
|---|---|
| `site --pipe M --floor F` | set the flat: copper pipe run needed in whole metres, and the floor (ground floor is 0); each call updates what it is given |
| `quote NAME --base AMT --on D [--pipe-per-m AMT] [--pipe-included M] [--floor-per-floor AMT] [--floor-from F] [--stand AMT] [--stabilizer AMT] [--gas AMT] [--extra LABEL=AMT ...] [--note T]` | record one installer's quote as parts; prints the total for this flat |
| `report [NAME] --as-of D` | compare the quotes for this flat; read-only |

Rules, all explicit:

- Pipe charged = (the flat's pipe metres minus the metres the quote includes)
  x the quote's per-metre rate. A quote with no per-metre rate is marked
  NO PIPE RATE and its total is treated as incomplete.
- Floor charged = (the flat's floor minus the quote's `--floor-from`) x the
  per-floor rate. No per-floor rate is marked NO FLOOR CHARGE, also
  incomplete.
- Stand, stabilizer, gas top-up and extras are added as logged.
- Complete quotes are listed cheapest first with their parts. Incomplete ones
  are listed separately, because their totals will grow.
- The spread and the amount over the cheapest are shown only across complete
  quotes.
- Amounts are rupees with at most 2 decimals, kept as integer paise. Every
  quote carries the date it was given; a quote dated after `--as-of` is left
  out. The tool never reads the clock.

## A run

Quoted arguments are shown as typed in a shell; the output is verbatim from a
real run (error text goes to stderr and is shown after the command).

```
$ python3 ac_quote_book.py site --pipe 6 --floor 3
site: copper pipe 6 m, floor 3
$ python3 ac_quote_book.py quote "Cool Air Services" --base 1500 --on 2026-12-08 --pipe-per-m 500 --pipe-included 3 --floor-per-floor 300 --floor-from 1
quote cool-air-services: Cool Air Services on 2026-12-08, total for this flat Rs 3600.00
$ python3 ac_quote_book.py quote "QuickFix" --base 999 --on 2026-12-08
quote quickfix: QuickFix on 2026-12-08, total for this flat Rs 999.00 (incomplete)
$ python3 ac_quote_book.py quote "Metro Cool" --base 1800 --on 2026-12-09 --pipe-per-m 600 --pipe-included 3 --floor-per-floor 200 --floor-from 0 --stand 700 --gas 900
quote metro-cool: Metro Cool on 2026-12-09, total for this flat Rs 5800.00
$ python3 ac_quote_book.py report --as-of 2026-12-12
ac-quote-book report as of 2026-12-12
site: copper pipe 6 m, floor 3
Only what you logged is counted. Prices are the installers' own; this is not a quote.

complete quotes, cheapest first:
  cool-air-services: Rs 3600.00
    base Rs 1500.00, pipe 3 m x Rs 500.00 = Rs 1500.00, floor 2 x Rs 300.00 = Rs 600.00
  metro-cool: Rs 5800.00
    base Rs 1800.00, pipe 3 m x Rs 600.00 = Rs 1800.00, floor 3 x Rs 200.00 = Rs 600.00, stand Rs 700.00, gas top-up Rs 900.00

incomplete, the total will grow:
  quickfix: Rs 999.00 logged so far
    base Rs 999.00
    ! NO PIPE RATE for the 6 m beyond the 0 m included
    ! NO FLOOR CHARGE for 3 floor(s) above 0

spread among complete quotes: Rs 3600.00 to Rs 5800.00, difference Rs 2200.00
over the cheapest: metro-cool Rs 2200.00
$ python3 ac_quote_book.py quote "Cool Air Services" --base 1200 --on 2026-12-10
error: quote from 'cool-air-services' already exists
```

The last command exits with code 2.

## Limits

- It records what you type. It does not know real rates, does not quote, does
  not book an installer and does not check anyone's work.
- The pipe run and floor are your own measurements and what the building
  charges. A wrong metre count gives a wrong comparison.
- A quote marked incomplete may be perfectly honest; the installer may simply
  have left rates out of the phone call. The tool does not guess them.
- It compares totals only. It says nothing about the quality of the work, the
  brand of pipe, or what a warranty covers.
- Amounts are in rupees, kept as integer paise. No GST, no invoices.
- Single user, one local file. No sync, no backups, no encryption. Installer
  names and notes are stored in plain text in the JSON file.
- Durability is limited to this: the store is written to a temp file and
  swapped in with an atomic replace, so a failed write leaves the old store
  in place. This is tested. Nothing more is claimed.

## Tests

```
python -m unittest -v
```

24 tests, standard library only, no clock or timezone dependence. CI runs on
ubuntu-24.04 and windows-latest with Python 3.9 and 3.13.

## License

MIT. See LICENSE.
