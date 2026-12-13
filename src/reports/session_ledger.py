"""Session ledger and reliability audit report generators."""

from __future__ import annotations

import csv
from pathlib import Path

from src.database.db import Database


class SessionLedgerGenerator:
    """Generates the complete session ledger and reliability reports."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def fetch_ledger_rows(self) -> list[dict]:
        """Fetch all sessions ordered deterministically by scheduled_start, session_id."""
        rows = self.db.connect().execute(
            """
            SELECT session_id, request_id, student_id, tutor_id, subject, grade_band,
                   language, scheduled_start, duration_minutes, status, booking_type,
                   base_price, package_discount_amount, surge_applied, surge_amount,
                   coupon_discount_amount, final_price, refund_amount, penalty_amount,
                   free_reschedule_count, match_score
            FROM sessions
            ORDER BY scheduled_start ASC, session_id ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]

    def export_ledger_csv(self, output_path: str | Path) -> Path:
        """Write session ledger to CSV."""
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = self.fetch_ledger_rows()
        fieldnames = [
            "session_id",
            "request_id",
            "student_id",
            "tutor_id",
            "subject",
            "grade_band",
            "language",
            "scheduled_start",
            "duration_minutes",
            "status",
            "booking_type",
            "base_price",
            "package_discount_amount",
            "surge_applied",
            "surge_amount",
            "coupon_discount_amount",
            "final_price",
            "refund_amount",
            "penalty_amount",
            "free_reschedule_count",
            "match_score",
        ]
        with path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        return path

    def format_ledger_table(self) -> str:
        """Return a formatted session ledger table."""
        rows = self.fetch_ledger_rows()
        if not rows:
            return "No sessions recorded."
        lines = [
            "=== SESSION LEDGER ===",
            f"{'Session':<10} {'Student':<10} {'Tutor':<10} {'Start':<17} {'Status':<18} {'Final':<9} {'Refund':<9} {'Penalty'}",
        ]
        for r in rows:
            lines.append(
                f"{r['session_id']:<10} {r['student_id']:<10} {r['tutor_id']:<10} "
                f"{r['scheduled_start'][:16]:<17} {r['status']:<18} "
                f"{r['final_price']:<9} {r['refund_amount']:<9} {r['penalty_amount']}"
            )
        return "\n".join(lines)

    def fetch_reliability_rows(self) -> list[dict]:
        """Fetch reliability change audit logs."""
        rows = self.db.connect().execute(
            """
            SELECT log_id, tutor_id, session_id, previous_score, delta, new_score, reason, logged_at
            FROM reliability_logs
            ORDER BY log_id ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]

    def export_reliability_csv(self, output_path: str | Path) -> Path:
        """Write reliability audit log to CSV."""
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = self.fetch_reliability_rows()
        fieldnames = [
            "log_id",
            "tutor_id",
            "session_id",
            "previous_score",
            "delta",
            "new_score",
            "reason",
            "logged_at",
        ]
        with path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        return path

    def format_reliability_table(self) -> str:
        """Return a formatted reliability report."""
        rows = self.fetch_reliability_rows()
        if not rows:
            return "No reliability changes recorded."
        lines = [
            "=== RELIABILITY REPORT ===",
            f"{'Tutor':<10} {'Session':<10} {'Prev':<7} {'Delta':<7} {'New':<7} {'Reason'}",
        ]
        for r in rows:
            lines.append(
                f"{r['tutor_id']:<10} {(r['session_id'] or '-'):<10} "
                f"{r['previous_score']:<7} {r['delta']:<7} {r['new_score']:<7} {r['reason']}"
            )
        return "\n".join(lines)
