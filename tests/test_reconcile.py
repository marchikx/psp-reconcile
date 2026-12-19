import json
import random
import tempfile
import time
import unittest
from pathlib import Path

from recon.__main__ import main
from recon.load import load, load_mapping
from recon.match import reconcile

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
MAPS = ROOT / "maps"


def run_a():
    ledger = load(FIX / "ledger.csv", load_mapping(MAPS / "ledger.json"), "ledger")
    provider = load(FIX / "psp_a.csv", load_mapping(MAPS / "psp_a.json"), "provider")
    return ledger, provider, reconcile(ledger, provider)


class ProviderA(unittest.TestCase):
    """Semicolons, decimal commas, dd.mm.yyyy, German headers, messy references."""

    @classmethod
    def setUpClass(cls):
        cls.ledger, cls.provider, cls.res = run_a()
        cls.by_kind = {}
        for i in cls.res.issues:
            cls.by_kind.setdefault(i.kind, []).append(i.ref)

    def test_every_difference_is_named(self):
        self.assertEqual(self.by_kind, {
            "duplicate_in_provider": ["TX1006"],
            "amount_mismatch": ["TX1002"],
            "missing_in_provider": ["TX1003"],
            "missing_in_ledger": ["TX1004"],
            "status_mismatch": ["TX1005"],
            "currency_mismatch": ["TX1007"],
            "date_gap": ["TX1008"],
        })

    def test_clean_rows_match_despite_formatting(self):
        # TX1001 (' tx1001 ', 'eur'), TX1006 (first of the duplicates), TX1009 ('1.234,50'), TX1010 (Declined = failed)
        self.assertEqual(self.res.matched, 4)

    def test_unreadable_row_is_reported_not_guessed(self):
        self.assertEqual(self.provider.unreadable, [{"source": "provider", "line": 12, "problem": "no digits in amount 'n/a'"}])

    def test_control_totals(self):
        t = self.res.totals
        self.assertEqual((t["ledger_lines"], t["provider_lines"], t["unreadable"]), (9, 11, 1))
        self.assertEqual(t["ledger_paid_cents"], {"EUR": 163360})
        self.assertEqual(t["provider_fees_cents"], {"EUR": 1460, "USD": 99})

    def test_amount_detail_shows_the_difference(self):
        issue = next(i for i in self.res.issues if i.kind == "amount_mismatch")
        self.assertEqual(issue.detail, "ledger 50.00 vs provider 49.99 (diff -0.01)")
        self.assertEqual((issue.ledger.line, issue.provider.line), (3, 3))


class ProviderB(unittest.TestCase):
    """Commas, thousands separators in quotes, timestamps, no currency column."""

    def test_matches(self):
        ledger = load(FIX / "ledger_usd.csv", load_mapping(MAPS / "ledger.json"), "ledger")
        provider = load(FIX / "psp_b.csv", load_mapping(MAPS / "psp_b.json"), "provider")
        res = reconcile(ledger, provider)
        self.assertEqual(res.issues, [])
        self.assertEqual(res.matched, 2)
        self.assertEqual(res.totals["provider_fees_cents"], {"USD": 3580})


class Cli(unittest.TestCase):
    def test_writes_reports_and_fails_on_differences(self):
        with tempfile.TemporaryDirectory() as d:
            code = main(["--ledger", str(FIX / "ledger.csv"), "--ledger-map", str(MAPS / "ledger.json"),
                         "--provider", str(FIX / "psp_a.csv"), "--provider-map", str(MAPS / "psp_a.json"), "--out", d])
            self.assertEqual(code, 1)
            summary = json.loads((Path(d) / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["matched"], 4)
            self.assertEqual(sum(summary["issues"].values()), 7)
            lines = (Path(d) / "issues.csv").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 8)


class Volume(unittest.TestCase):
    def test_two_hundred_thousand_rows(self):
        rnd = random.Random(7)
        n = 200_000
        with tempfile.TemporaryDirectory() as d:
            lp, pp = Path(d) / "l.csv", Path(d) / "p.csv"
            led = ["psp_reference,created_at,amount,currency,status"]
            psp = ["Transaction ID;Datum;Betrag;Währung;Status;Gebühr"]
            broken = set(rnd.sample(range(n), 50))
            for k in range(n):
                cents = rnd.randint(100, 500_000)
                led.append(f"T{k},2026-12-01,{cents // 100}.{cents % 100:02d},EUR,paid")
                pc = cents + (1 if k in broken else 0)
                psp.append(f"T{k};01.12.2026;{pc // 100},{pc % 100:02d};EUR;Succeeded;0,00")
            lp.write_text("\n".join(led), encoding="utf-8")
            pp.write_text("\n".join(psp), encoding="utf-8")
            t0 = time.perf_counter()
            res = reconcile(load(lp, load_mapping(MAPS / "ledger.json"), "ledger"),
                            load(pp, load_mapping(MAPS / "psp_a.json"), "provider"))
            took = time.perf_counter() - t0
            self.assertEqual(res.count()["amount_mismatch"], 50)
            self.assertEqual(res.matched, n - 50)
            self.assertLess(took, 60)
            print(f"\n200k rows reconciled in {took:.1f}s")


if __name__ == "__main__":
    unittest.main()
