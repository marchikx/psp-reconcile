"""python -m recon --ledger ledger.csv --ledger-map maps/ledger.json --provider psp.csv --provider-map maps/psp_a.json --out out/"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from .load import load, load_mapping
from .match import KINDS, reconcile


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="recon", description=__doc__)
    ap.add_argument("--ledger", required=True, type=Path)
    ap.add_argument("--ledger-map", required=True, type=Path)
    ap.add_argument("--provider", required=True, type=Path)
    ap.add_argument("--provider-map", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--max-date-gap", type=int, default=2)
    a = ap.parse_args(argv)

    ledger = load(a.ledger, load_mapping(a.ledger_map), "ledger")
    provider = load(a.provider, load_mapping(a.provider_map), "provider")
    res = reconcile(ledger, provider, a.max_date_gap)

    a.out.mkdir(parents=True, exist_ok=True)
    with open(a.out / "issues.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["kind", "ref", "ledger_line", "provider_line", "detail"])
        for i in res.issues:
            w.writerow([i.kind, i.ref, i.ledger.line if i.ledger else "", i.provider.line if i.provider else "", i.detail])
    with open(a.out / "unreadable.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["source", "line", "problem"])
        w.writeheader()
        w.writerows(ledger.unreadable + provider.unreadable)
    counts = res.count()
    summary = {"matched": res.matched, "issues": {k: counts.get(k, 0) for k in KINDS}, **res.totals}
    (a.out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print(f"matched {res.matched}")
    for k in KINDS:
        if counts.get(k):
            print(f"{k:24} {counts[k]}")
    print(f"unreadable lines         {res.totals['unreadable']}")
    return 1 if res.issues or res.totals["unreadable"] else 0


if __name__ == "__main__":
    sys.exit(main())
