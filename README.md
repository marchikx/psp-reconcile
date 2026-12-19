# psp-reconcile

[![test](https://github.com/marchikx/psp-reconcile/actions/workflows/test.yml/badge.svg)](https://github.com/marchikx/psp-reconcile/actions/workflows/test.yml)

Reconcile a payment provider's export (PSP settlement or transaction report) against your own ledger, and get every difference named, with the line number in each file. Python standard library only, nothing to install.

Each provider exports differently: semicolons or commas, `1.234,50` or `1,234.50`, `01.12.2026` or ISO timestamps, `Succeeded` / `Completed` / `Declined`, references with spaces and lower case. A small JSON map per provider turns that into one shape; the matcher then compares by reference.

## What it reports

| Kind | Meaning |
|---|---|
| `missing_in_provider` | in the ledger, not in the provider export |
| `missing_in_ledger` | the provider has it, the ledger does not |
| `amount_mismatch` | same reference, different amount (shows the diff to the cent) |
| `currency_mismatch` | same reference, different currency |
| `status_mismatch` | e.g. paid in the ledger, refunded at the provider |
| `date_gap` | dates further apart than `--max-date-gap` days (default 2) |
| `duplicate_in_provider` / `duplicate_in_ledger` | the same reference twice |

Plus `unreadable.csv`: rows whose amount, date or status cannot be read are listed with the reason, never guessed. Control totals in `summary.json` (lines read, paid totals per currency, provider fees per currency) and a built-in check that every line is either read or reported, so nothing is dropped silently.

## Run it

```bash
python -m recon \
  --ledger tests/fixtures/ledger.csv --ledger-map maps/ledger.json \
  --provider tests/fixtures/psp_a.csv --provider-map maps/psp_a.json \
  --out out/
```

```
matched 4
missing_in_provider      1
missing_in_ledger        1
amount_mismatch          1
currency_mismatch        1
status_mismatch          1
date_gap                 1
duplicate_in_provider    1
unreadable lines         1
```

Exit code is `1` when there is anything to look at, so it can gate a scheduled job.

A new provider is a new map file, for example `maps/psp_a.json`:

```json
{"delimiter": ";", "columns": {"ref": "Transaction ID", "date": "Datum", "amount": "Betrag",
 "currency": "Währung", "status": "Status", "fee": "Gebühr"}}
```

## Tests

`python -m unittest discover -s tests -t .` runs 14 tests (CI on Python 3.11 and 3.13):

- amounts in 9 provider formats to exact cents without floats; `n/a`, empty and 3-decimal values refused;
- 7 date formats including timestamps; 4 status vocabularies; reference cleanup;
- a fixture provider export with one of every difference above, each found on the right reference, and the clean rows still matched despite formatting;
- a second provider with quoted thousands separators, timestamps and no currency column;
- the CLI writes the reports and exits 1;
- 200,000 generated rows with 50 one-cent differences: exactly those 50 are found, in 3–4 s on the GitHub Actions runner.

Do the tests bite? Breaking the code on purpose:

| Mutation | Result |
|---|---|
| reference no longer upper-cased | 6 failures |
| decimal comma and dot swapped | 14 failures, 2 errors |
| duplicate check turned off | 2 failures |

While adding a date cache for speed, the test for an unknown date format caught a `NameError` in the new code before it was committed.

## Known limits

- `1,234` with no decimals is ambiguous (one thousand or 1.234) and is refused rather than guessed.
- Matching is by reference only; fuzzy matching by amount and date for providers without shared references is not implemented.
- One provider file per run; run it once per provider.

## The same check in Google Sheets

For a quick look without code, with the ledger in `Ledger!A:E` and the provider export in `PSP!A:E` (reference in column A, amount in C):

```
Missing in provider:  =FILTER(Ledger!A2:A, ISNA(MATCH(Ledger!A2:A, PSP!A2:A, 0)))
Amount differs:       =FILTER(Ledger!A2:A, Ledger!C2:C <> IFNA(XLOOKUP(Ledger!A2:A, PSP!A2:A, PSP!C2:C), Ledger!C2:C))
Duplicates in PSP:    =QUERY(PSP!A2:A, "select A, count(A) where A is not null group by A having count(A) > 1", 0)
```

The tool exists because those formulas stop being reliable once formats differ between providers and files reach hundreds of thousands of rows.

## How it was built

Written with Claude Code; I chose the cases, read the code and ran each mutation. MIT license.
