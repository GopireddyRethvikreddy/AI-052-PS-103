"""Weekly tutor payout statement generator."""

from __future__ import annotations

import csv
from pathlib import Path

from src.database.db import Database


class PayoutStatementGenerator:
    """Generates weekly tutor payout statements (stdout and CSV)."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def fetch_rows(self) -> list[dict]:
        """Fetch all computed payouts ordered by week_start, tutor_id."""
        rows = self.db.connect().execute(
            """
            SELECT payout_id, tutor_id, week_start, week_end, payout_date,
                   completed_sessions, commission_rate, gross_earnings,
                   commission_amount, penalties_amount, carried_forward_in,
                   eligible_payout_before_tds, tds_amount, net_payout,
                   carried_forward_out, status
            FROM payouts
            WHERE completed_sessions > 0
               OR penalties_amount != '0.00'
               OR carried_forward_in != '0.00'
            ORDER BY week_start ASC, tutor_id ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]

    def export_csv(self, output_path: str | Path) -> Path:
        """Write weekly payout statements to CSV."""
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = self.fetch_rows()
        fieldnames = [
            "payout_id",
            "tutor_id",
            "week_start",
            "week_end",
            "payout_date",
            "completed_sessions",
            "commission_rate",
            "gross_earnings",
            "commission_amount",
            "penalties_amount",
            "carried_forward_in",
            "eligible_payout_before_tds",
            "tds_amount",
            "net_payout",
            "carried_forward_out",
            "status",
        ]
        with path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        return path

    def format_table(self) -> str:
        """Return a formatted weekly payout statement."""
        rows = self.fetch_rows()
        if not rows:
            return "No payouts calculated."
        lines = [
            "=== WEEKLY PAYOUT STATEMENTS ===",
            f"{'Week':<12} {'Tutor':<8} {'Sess':<5} {'Tier':<6} {'Gross':<10} {'Comm':<9} {'Pen':<8} {'TDS':<8} {'Net':<10} {'Status'}",
        ]
        for r in rows:
            lines.append(
                f"{r['week_start']:<12} {r['tutor_id']:<8} {r['completed_sessions']:<5} "
                f"{r['commission_rate']:<6} {r['gross_earnings']:<10} "
                f"{r['commission_amount']:<9} {r['penalties_amount']:<8} "
                f"{r['tds_amount']:<8} {r['net_payout']:<10} {r['status']}"
            )
        return "\n".join(lines)
