# AI-052-PS-103: Online Tutoring Marketplace Session Matching, Cancellation & Tutor Payout Engine

A command-file-driven backend engine in **Python 3.10+** with **SQLite** persistence, deterministic tutor matching, dynamic pricing, cancellation/reschedule enforcement, reliability & rating tracking, and weekly tutor payout settlement.

## Project Structure

```text
AI-052-PS-103/
├── src/
│   ├── models/          # Tutor, Student, Session, Package, Coupon, Payout, Exceptions
│   ├── services/        # Matching, Pricing, Session, Cancellation, Rating, Reliability, Payout
│   ├── database/        # SQLite connection manager (db.py) & schema.sql
│   ├── engine/          # CommandProcessor & MarketplaceEngine facade
│   └── reports/         # Match decisions, session ledger, reliability & payout statements
├── data/                # Sample tutors.csv, students.csv, requests.csv, events.json
├── tests/               # Pytest suite (unit, integration, and all 12 edge cases)
├── docs/                # Design document, business rules (BR-01..BR-12), decision log
├── output/              # Generated SQLite DB and CSV reports
├── main.py              # CLI entry point
├── pytest.ini
└── requirements.txt
```

## Installation

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
```

## CLI Execution

Run the complete end-to-end pipeline on `data/`:

```bash
python main.py --run-all
```

Or run individual stages:

```bash
python main.py --init
python main.py --register-tutors data/tutors.csv
python main.py --register-students data/students.csv
python main.py --process-requests data/requests.csv
python main.py --process-events data/events.json
python main.py --generate-ledger
python main.py --calculate-payouts
```

## Running Tests

```bash
pytest -v
```
