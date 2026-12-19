import unittest

from recon import normalize as n


class Amounts(unittest.TestCase):
    def test_formats_from_different_providers(self):
        cases = {"120,00": 12000, "1.234,50": 123450, "1,234.50": 123450, "1234.5": 123450,
                 "€ 9,99": 999, "-12": -1200, "1 000,01": 100001, "0,1": 10, "1\u00a0500,00": 150000}
        for raw, cents in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(n.amount_cents(raw), cents)

    def test_refuses_to_guess(self):
        for raw in ("n/a", "", "1,2345", "abc"):
            with self.subTest(raw=raw), self.assertRaises(n.ValueProblem):
                n.amount_cents(raw)


class Dates(unittest.TestCase):
    def test_formats(self):
        for raw in ("2026-12-01", "01.12.2026", "01/12/2026", "2026/12/01", "20261201", "2026-12-01T23:10:00Z", "2026-12-01 08:00:00"):
            with self.subTest(raw=raw):
                self.assertEqual(n.iso_date(raw), "2026-12-01")

    def test_unknown_format(self):
        with self.assertRaises(n.ValueProblem):
            n.iso_date("Dec 1st")


class Statuses(unittest.TestCase):
    def test_vocabulary(self):
        self.assertEqual(n.status("Succeeded"), "paid")
        self.assertEqual(n.status("charged-back"), "refunded")
        self.assertEqual(n.status(" Declined "), "failed")
        self.assertEqual(n.status("In progress"), "pending")
        with self.assertRaises(n.ValueProblem):
            n.status("weird")

    def test_reference_cleanup(self):
        self.assertEqual(n.ref("  tx 1001 "), "TX1001")
        self.assertEqual(n.ref("'b-1'"), "B-1")


if __name__ == "__main__":
    unittest.main()
