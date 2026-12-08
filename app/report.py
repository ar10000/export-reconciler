"""The one-page report and the exceptions file. Rounding happens here only (rule REC-03)."""

from __future__ import annotations

import csv
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from app.money import for_display, total
from app.reconcile import REASONS, Bridge, Difference, Result

ROUTINE = {"not_paid_out_yet"}  # expected every month; listed, but nothing to fix


def _euros(amount: Decimal, signed: bool = False) -> str:
    text = for_display(abs(amount))
    if not signed:
        return text if amount >= 0 else f"-{text}"
    return f"+{text}" if amount > 0 else f"-{text}" if amount < 0 else text


def _bridge_table(bridge: Bridge) -> list[str]:
    groups: dict[str, list[Difference]] = defaultdict(list)
    for d in bridge.differences:
        groups[d.reason].append(d)
    rows = [
        "| | Count | € |",
        "|---|---:|---:|",
        f"| **{bridge.start_label}** | | **{_euros(bridge.start)}** |",
    ]
    for reason in REASONS:
        if reason in groups:
            items = groups[reason]
            amount = total(d.effect for d in items)
            rows.append(f"| {REASONS[reason]} | {len(items)} | {_euros(amount, signed=True)} |")
    rows.append(f"| **{bridge.end_label}** | | **{_euros(bridge.end)}** |")
    status = "closes" if bridge.closes else "**does not close**"
    rows.append(f"| Unexplained ({status}) | | {_euros(bridge.unexplained)} |")
    return rows


def _detail(differences: list[Difference]) -> list[str]:
    rows = ["| Reason | Reference | € | Note |", "|---|---|---:|---|"]
    for d in differences:
        rows.append(f"| {REASONS[d.reason]} | {d.ref} | {_euros(d.effect, True)} | {d.note} |")
    return rows


def render(result: Result) -> str:
    to_fix = [
        d
        for bridge in (result.crm_to_processor, result.processor_to_bank)
        for d in bridge.differences
        if d.reason not in ROUTINE
    ] + result.flags
    verdict = (
        "Both bridges close to the cent: every difference below has a reason."
        if result.closes
        else "**At least one bridge does not close. Do not book this month yet.**"
    )
    lines = [
        f"# Reconciliation, {result.month}",
        "",
        verdict,
        "",
        "## 1. CRM to payment processor",
        "",
        *_bridge_table(result.crm_to_processor),
        "",
        "## 2. Payment processor to bank",
        "",
        *_bridge_table(result.processor_to_bank),
        "",
        f"## To look at ({len(to_fix)})",
        "",
        "Every difference except payments not paid out yet, plus refunds the CRM still counts.",
        "",
        *_detail(to_fix),
        "",
    ]
    return "\n".join(lines)


def write_exceptions(path: Path, result: Result) -> None:
    """Every difference and flag, one per row, for whoever works through them."""
    bridges = [
        ("crm_to_processor", result.crm_to_processor),
        ("processor_to_bank", result.processor_to_bank),
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["bridge", "reason", "reference", "effect_eur", "note"])
        for name, bridge in bridges:
            for d in bridge.differences:
                w.writerow([name, d.reason, d.ref, for_display(d.effect).replace(",", ""), d.note])
        for d in result.flags:
            w.writerow(["flag", d.reason, d.ref, for_display(d.effect).replace(",", ""), d.note])
