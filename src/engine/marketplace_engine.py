"""High-level orchestration facade for the tutoring marketplace engine."""

from __future__ import annotations

from pathlib import Path

from src.database.db import DEFAULT_DB_PATH, Database
from src.engine.command_processor import CommandProcessor
from src.reports.match_report import MatchReportGenerator
from src.reports.payout_statement import PayoutStatementGenerator
from src.reports.session_ledger import SessionLedgerGenerator
from src.services.payout_service import PayoutService


class MarketplaceEngine:
    """Coordinates database initialization, command execution, payouts, and reports."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH, output_dir: str | Path = "output") -> None:
        self.db = Database(db_path)
        self.output_dir = Path(output_dir)
        self.processor = CommandProcessor(self.db)
        self.payout_service = PayoutService(self.db)
        self.match_report = MatchReportGenerator(self.db)
        self.session_ledger = SessionLedgerGenerator(self.db)
        self.payout_statement = PayoutStatementGenerator(self.db)

    def init_db(self, reset: bool = False) -> None:
        """Initialize or reset the SQLite database."""
        if reset:
            self.db.reset()
        else:
            self.db.initialize()

    def register_tutors(self, csv_path: str | Path) -> int:
        """Register tutors from CSV."""
        return self.processor.load_tutors_csv(csv_path)

    def register_students(self, csv_path: str | Path) -> int:
        """Register students from CSV."""
        return self.processor.load_students_csv(csv_path)

    def process_requests(self, csv_path: str | Path) -> int:
        """Process session requests from CSV."""
        return self.processor.process_requests_csv(csv_path)

    def process_events(self, json_path: str | Path) -> int:
        """Process lifecycle events from JSON."""
        return self.processor.process_events_json(json_path)

    def calculate_payouts(self) -> int:
        """Compute weekly payouts for all active weeks and tutors."""
        payouts = self.payout_service.calculate_all_weekly_payouts()
        return len(payouts)

    def generate_reports(self) -> dict[str, Path]:
        """Export all CSV reports to output_dir and return their paths."""
        self.output_dir.mkdir(parents=True, exist_ok=True)
        return {
            "match_decisions": self.match_report.export_csv(self.output_dir / "match_decisions.csv"),
            "session_ledger": self.session_ledger.export_ledger_csv(self.output_dir / "session_ledger.csv"),
            "reliability_report": self.session_ledger.export_reliability_csv(self.output_dir / "reliability_report.csv"),
            "payout_statements": self.payout_statement.export_csv(self.output_dir / "payout_statements.csv"),
        }

    def close(self) -> None:
        """Close underlying database connection."""
        self.db.close()
