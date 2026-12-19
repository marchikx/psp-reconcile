"""Match provider rows to ledger rows by reference and explain every difference."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .load import Loaded, Row
from .normalize import days_between

KINDS = (
    "missing_in_provider",
    "missing_in_ledger",
    "amount_mismatch",
    "currency_mismatch",
    "status_mismatch",
    "date_gap",
    "duplicate_in_provider",
    "duplicate_in_ledger",
)


@dataclass
class Issue:
    kind: str
    ref: str
    ledger: Row | None
    provider: Row | None
    detail: str


@dataclass
class Result:
    matched: int = 0
    issues: list[Issue] = field(default_factory=list)
    totals: dict = field(default_factory=dict)

    def count(self) -> Counter:
        return Counter(i.kind for i in self.issues)


def _index(rows: list[Row]) -> dict[str, list[Row]]:
    idx: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        idx[r.ref].append(r)
    return idx


def _sum_by_currency(rows: list[Row], attr: str) -> dict[str, int]:
    acc: dict[str, int] = defaultdict(int)
    for r in rows:
        acc[r.currency] += getattr(r, attr)
    return dict(sorted(acc.items()))


def reconcile(ledger: Loaded, provider: Loaded, max_date_gap_days: int = 2) -> Result:
    res = Result()
    led, prov = _index(ledger.rows), _index(provider.rows)

    for ref, rows in prov.items():
        if len(rows) > 1:
            res.issues.append(Issue("duplicate_in_provider", ref, None, rows[1], f"{len(rows)} rows, lines {[r.line for r in rows]}"))
    for ref, rows in led.items():
        if len(rows) > 1:
            res.issues.append(Issue("duplicate_in_ledger", ref, rows[1], None, f"{len(rows)} rows, lines {[r.line for r in rows]}"))

    for ref in sorted(led.keys() | prov.keys()):
        l_rows, p_rows = led.get(ref), prov.get(ref)
        if not p_rows:
            res.issues.append(Issue("missing_in_provider", ref, l_rows[0], None, "in ledger, not in provider export"))
            continue
        if not l_rows:
            res.issues.append(Issue("missing_in_ledger", ref, None, p_rows[0], "in provider export, not in ledger"))
            continue
        l, p = l_rows[0], p_rows[0]
        clean = True
        if l.currency != p.currency:
            res.issues.append(Issue("currency_mismatch", ref, l, p, f"ledger {l.currency} vs provider {p.currency}"))
            clean = False
        elif l.amount != p.amount:
            res.issues.append(Issue("amount_mismatch", ref, l, p, f"ledger {l.amount/100:.2f} vs provider {p.amount/100:.2f} (diff {(p.amount-l.amount)/100:+.2f})"))
            clean = False
        if l.status != p.status:
            res.issues.append(Issue("status_mismatch", ref, l, p, f"ledger {l.status} vs provider {p.status}"))
            clean = False
        gap = days_between(l.date, p.date)
        if gap > max_date_gap_days:
            res.issues.append(Issue("date_gap", ref, l, p, f"{gap} days apart ({l.date} vs {p.date})"))
            clean = False
        if clean:
            res.matched += 1

    paid_l = [r for r in ledger.rows if r.status == "paid"]
    paid_p = [r for r in provider.rows if r.status == "paid"]
    res.totals = {
        "ledger_lines": ledger.lines,
        "provider_lines": provider.lines,
        "ledger_rows_read": len(ledger.rows),
        "provider_rows_read": len(provider.rows),
        "unreadable": len(ledger.unreadable) + len(provider.unreadable),
        "ledger_paid_cents": _sum_by_currency(paid_l, "amount"),
        "provider_paid_cents": _sum_by_currency(paid_p, "amount"),
        "provider_fees_cents": _sum_by_currency(provider.rows, "fee"),
    }
    # Control check: every line is either read or reported as unreadable — nothing silently dropped.
    assert res.totals["ledger_lines"] == len(ledger.rows) + len(ledger.unreadable)
    assert res.totals["provider_lines"] == len(provider.rows) + len(provider.unreadable)
    return res
