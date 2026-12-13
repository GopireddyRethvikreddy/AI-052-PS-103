"""Command-line entry point for AI-052-PS-103 Tutoring Marketplace Engine."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.database.db import DEFAULT_DB_PATH
from src.engine.marketplace_engine import MarketplaceEngine


def build_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="AI-052-PS-103: Online Tutoring Marketplace Engine"
    )
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="Path to SQLite database")
    parser.add_argument("--output-dir", default="output", help="Directory for generated CSV reports")
    parser.add_argument("--init", action="store_true", help="Initialize (reset) the SQLite database")
    parser.add_argument("--register-tutors", metavar="CSV", help="Register tutors from CSV file")
    parser.add_argument("--register-students", metavar="CSV", help="Register students from CSV file")
    parser.add_argument("--process-requests", metavar="CSV", help="Process session requests from CSV file")
    parser.add_argument("--process-events", metavar="JSON", help="Process lifecycle events from JSON file")
    parser.add_argument("--generate-ledger", action="store_true", help="Generate and print session/match/reliability reports")
    parser.add_argument("--calculate-payouts", action="store_true", help="Calculate weekly payouts and print statement")
    parser.add_argument("--run-all", action="store_true", help="Run full end-to-end pipeline on data/ files")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Execute CLI commands."""
    parser = build_parser()
    args = parser.parse_args(argv)
    engine = MarketplaceEngine(db_path=args.db, output_dir=args.output_dir)

    try:
        if args.run_all:
            engine.init_db(reset=True)
            t_cnt = engine.register_tutors("data/tutors.csv")
            s_cnt = engine.register_students("data/students.csv")
            r_cnt = engine.process_requests("data/requests.csv")
            e_cnt = engine.process_events("data/events.json")
            p_cnt = engine.calculate_payouts()
            paths = engine.generate_reports()
            print(f"Initialized DB | Tutors: {t_cnt} | Students: {s_cnt} | Requests: {r_cnt} | Events: {e_cnt} | Payouts: {p_cnt}")
            print()
            print(engine.match_report.format_table())
            print()
            print(engine.session_ledger.format_ledger_table())
            print()
            print(engine.session_ledger.format_reliability_table())
            print()
            print(engine.payout_statement.format_table())
            print()
            print("Exported reports:", {k: str(v) for k, v in paths.items()})
            return 0

        if args.init:
            engine.init_db(reset=True)
            print(f"Database initialized at {Path(args.db)}")
        else:
            engine.init_db(reset=False)

        if args.register_tutors:
            cnt = engine.register_tutors(args.register_tutors)
            print(f"Registered {cnt} tutors from {args.register_tutors}")

        if args.register_students:
            cnt = engine.register_students(args.register_students)
            print(f"Registered {cnt} students from {args.register_students}")

        if args.process_requests:
            cnt = engine.process_requests(args.process_requests)
            print(f"Processed {cnt} session requests from {args.process_requests}")

        if args.process_events:
            cnt = engine.process_events(args.process_events)
            print(f"Processed {cnt} events from {args.process_events}")

        if args.generate_ledger:
            paths = engine.generate_reports()
            print(engine.match_report.format_table())
            print()
            print(engine.session_ledger.format_ledger_table())
            print()
            print(engine.session_ledger.format_reliability_table())
            print("Exported:", {k: str(v) for k, v in paths.items()})

        if args.calculate_payouts:
            cnt = engine.calculate_payouts()
            engine.payout_statement.export_csv(Path(args.output_dir) / "payout_statements.csv")
            print(f"Calculated {cnt} weekly payouts.")
            print(engine.payout_statement.format_table())

        return 0
    finally:
        engine.close()


if __name__ == "__main__":
    raise SystemExit(main())
