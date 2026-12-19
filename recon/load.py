"""Read CSV exports with their own delimiter, header names and encoding into one row shape."""
from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field
from pathlib import Path

from . import normalize as n

FIELDS = ("ref", "date", "amount", "currency", "status")


@dataclass
class Row:
    source: str
    line: int
    ref: str
    date: str
    amount: int  # cents
    currency: str
    status: str
    fee: int = 0  # cents, provider rows only


@dataclass
class Loaded:
    rows: list[Row] = field(default_factory=list)
    unreadable: list[dict] = field(default_factory=list)
    lines: int = 0


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1251", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"cannot decode {path}")


def load(path: Path, mapping: dict, source: str) -> Loaded:
    """mapping: {"delimiter": ";" (optional), "columns": {ref,date,amount,currency,status,fee?}, "currency": default}"""
    text = read_text(path)
    delimiter = mapping.get("delimiter") or csv.Sniffer().sniff(text[:4096], delimiters=",;\t|").delimiter
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    cols = mapping["columns"]
    missing = [c for c in cols.values() if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"{source}: columns not in file: {missing}; file has {reader.fieldnames}")
    out = Loaded()
    for line_no, rec in enumerate(reader, start=2):
        out.lines += 1
        try:
            cur = rec.get(cols["currency"]) if "currency" in cols else mapping.get("currency", "")
            row = Row(
                source=source,
                line=line_no,
                ref=n.ref(rec[cols["ref"]]),
                date=n.iso_date(rec[cols["date"]]),
                amount=n.amount_cents(rec[cols["amount"]]),
                currency=n.currency(cur),
                status=n.status(rec[cols["status"]]),
                fee=n.amount_cents(rec[cols["fee"]]) if cols.get("fee") and (rec.get(cols["fee"]) or "").strip() else 0,
            )
            if not row.ref:
                raise n.ValueProblem("empty reference")
        except n.ValueProblem as e:
            out.unreadable.append({"source": source, "line": line_no, "problem": str(e)})
            continue
        out.rows.append(row)
    return out


def load_mapping(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))
