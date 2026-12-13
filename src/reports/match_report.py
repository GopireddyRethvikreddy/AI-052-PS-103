"""Match decisions report generator."""

from __future__ import annotations

import csv
from pathlib import Path

from src.database.db import Database


class MatchReportGenerator:
    """Generates deterministic match decision reports (stdout and CSV)."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def fetch_rows(self) -> list[dict]:
        """Fetch all match decisions ordered by decision_id."""
        rows = self.db.connect().execute(
            """
            SELECT request_id, student_id, selected_tutor_id, eligible_tutor_ids,
                   match_score, surge_applied, status, reason, created_at
            FROM match_decisions
            ORDER BY decision_id ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]

    def export_csv(self, output_path: str | Path) -> Path:
        """Write match decisions to CSV."""
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = self.fetch_rows()
        fieldnames = [
            "request_id",
            "student_id",
            "selected_tutor_id",
            "eligible_tutor_ids",
            "match_score",
            "surge_applied",
            "status",
            "reason",
            "created_at",
        ]
        with path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        return path

    def format_table(self) -> str:
        """Return a human-readable match decision summary."""
        rows = self.fetch_rows()
        if not rows:
            return "No match decisions recorded."
        lines = [
            "=== MATCH DECISIONS ===",
            f"{'Request':<10} {'Student':<10} {'Tutor':<10} {'Score':<10} {'Surge':<6} {'Status':<10} {'Eligible'}",
        ]
        for r in rows:
            lines.append(
                f"{r['request_id']:<10} {r['student_id']:<10} "
                f"{(r['selected_tutor_id'] or '-'):<10} {(r['match_score'] or '-'):<10} "
                f"{('YES' if r['surge_applied'] else 'NO'):<6} {r['status']:<10} "
                f"{r['eligible_tutor_ids']}"
            )
        return "\n".join(lines)
