"""Weekly tutor payout engine with commission tiers, carry-forward, and TDS 194J."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

from src.database.db import Database
from src.models.payout import Payout
from src.services.pricing_service import round_money

MIN_PAYOUT_THRESHOLD = Decimal("500.00")
TDS_ANNUAL_THRESHOLD = Decimal("30000.00")
TDS_RATE = Decimal("0.10")


def commission_rate_for_sessions(completed_count: int) -> Decimal:
    """Return platform commission rate at week close based on completed sessions."""
    if completed_count < 10:
        return Decimal("0.25")
    if completed_count <= 24:
        return Decimal("0.20")
    return Decimal("0.15")


class PayoutService:
    """Computes and persists weekly Monday-Sunday tutor payouts (paid Wednesday)."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def calculate_weekly_payout(self, tutor_id: str, week_start: date) -> Payout:
        """Calculate and store payout for a tutor for the Monday-Sunday week starting week_start."""
        if week_start.weekday() != 0:
            week_start = week_start - timedelta(days=week_start.weekday())
        week_end = week_start + timedelta(days=6)
        payout_date = week_end + timedelta(days=3)  # Wednesday

        start_dt = datetime.combine(week_start, datetime.min.time())
        end_dt = datetime.combine(week_end, datetime.max.time())

        conn = self.db.connect()
        # Completed sessions in this week determine commission tier & earnings
        completed_rows = conn.execute(
            """
            SELECT final_price FROM sessions
            WHERE tutor_id = ?
              AND status IN ('COMPLETED', 'NO_SHOW_STUDENT')
              AND scheduled_start >= ?
              AND scheduled_start <= ?
            """,
            (tutor_id, start_dt.isoformat(), end_dt.isoformat()),
        ).fetchall()

        completed_count = len(completed_rows)
        gross_earnings = round_money(
            sum((Decimal(r["final_price"]) for r in completed_rows), Decimal("0.00"))
        )
        comm_rate = commission_rate_for_sessions(completed_count)
        commission_amount = round_money(gross_earnings * comm_rate)

        # Penalties from tutor cancellations/no-shows updated/logged in this week
        penalty_rows = conn.execute(
            """
            SELECT penalty_amount FROM tutor_cancellations
            WHERE tutor_id = ?
              AND cancelled_at >= ?
              AND cancelled_at <= ?
            """,
            (tutor_id, start_dt.isoformat(), end_dt.isoformat()),
        ).fetchall()
        penalties_amount = round_money(
            sum((Decimal(r["penalty_amount"]) for r in penalty_rows), Decimal("0.00"))
        )

        # Previous week's carried-forward balance
        prev_row = conn.execute(
            """
            SELECT carried_forward_out FROM payouts
            WHERE tutor_id = ? AND week_start < ?
            ORDER BY week_start DESC
            LIMIT 1
            """,
            (tutor_id, week_start.isoformat()),
        ).fetchone()
        carried_forward_in = (
            Decimal(prev_row["carried_forward_out"]) if prev_row else Decimal("0.00")
        )

        eligible_before_tds = round_money(
            gross_earnings - commission_amount - penalties_amount + carried_forward_in
        )

        if eligible_before_tds < MIN_PAYOUT_THRESHOLD:
            tds_amount = Decimal("0.00")
            net_payout = Decimal("0.00")
            carried_forward_out = eligible_before_tds
            status = "CARRIED_FORWARD"
        else:
            # Check cumulative annual payout in the payout_date's year
            year_start = f"{payout_date.year}-01-01"
            year_end = f"{payout_date.year}-12-31"
            ann_row = conn.execute(
                """
                SELECT COALESCE(SUM(CAST(eligible_payout_before_tds AS REAL)), 0) AS total_paid
                FROM payouts
                WHERE tutor_id = ?
                  AND status = 'PAID'
                  AND payout_date >= ?
                  AND payout_date <= ?
                  AND week_start < ?
                """,
                (tutor_id, year_start, year_end, week_start.isoformat()),
            ).fetchone()
            # Use exact Decimal sum from rows to avoid float drift
            ann_rows = conn.execute(
                """
                SELECT eligible_payout_before_tds FROM payouts
                WHERE tutor_id = ?
                  AND status = 'PAID'
                  AND payout_date >= ?
                  AND payout_date <= ?
                  AND week_start < ?
                """,
                (tutor_id, year_start, year_end, week_start.isoformat()),
            ).fetchall()
            cumulative_before = sum(
                (Decimal(r["eligible_payout_before_tds"]) for r in ann_rows), Decimal("0.00")
            )

            if cumulative_before + eligible_before_tds > TDS_ANNUAL_THRESHOLD:
                tds_amount = round_money(eligible_before_tds * TDS_RATE)
            else:
                tds_amount = Decimal("0.00")

            net_payout = round_money(eligible_before_tds - tds_amount)
            carried_forward_out = Decimal("0.00")
            status = "PAID"

        payout_id = f"PAY-{tutor_id}-{week_start.isoformat()}"
        payout = Payout(
            payout_id=payout_id,
            tutor_id=tutor_id,
            week_start=week_start,
            week_end=week_end,
            payout_date=payout_date,
            completed_sessions=completed_count,
            commission_rate=comm_rate,
            gross_earnings=gross_earnings,
            commission_amount=commission_amount,
            penalties_amount=penalties_amount,
            carried_forward_in=carried_forward_in,
            eligible_payout_before_tds=eligible_before_tds,
            tds_amount=tds_amount,
            net_payout=net_payout,
            carried_forward_out=carried_forward_out,
            status=status,
        )

        with self.db.transaction() as tx:
            tx.execute(
                """
                INSERT INTO payouts (
                    payout_id, tutor_id, week_start, week_end, payout_date,
                    completed_sessions, commission_rate, gross_earnings, commission_amount,
                    penalties_amount, carried_forward_in, eligible_payout_before_tds,
                    tds_amount, net_payout, carried_forward_out, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(tutor_id, week_start) DO UPDATE SET
                    completed_sessions = excluded.completed_sessions,
                    commission_rate = excluded.commission_rate,
                    gross_earnings = excluded.gross_earnings,
                    commission_amount = excluded.commission_amount,
                    penalties_amount = excluded.penalties_amount,
                    carried_forward_in = excluded.carried_forward_in,
                    eligible_payout_before_tds = excluded.eligible_payout_before_tds,
                    tds_amount = excluded.tds_amount,
                    net_payout = excluded.net_payout,
                    carried_forward_out = excluded.carried_forward_out,
                    status = excluded.status
                """,
                (
                    payout.payout_id,
                    payout.tutor_id,
                    payout.week_start.isoformat(),
                    payout.week_end.isoformat(),
                    payout.payout_date.isoformat(),
                    payout.completed_sessions,
                    str(payout.commission_rate),
                    str(payout.gross_earnings),
                    str(payout.commission_amount),
                    str(payout.penalties_amount),
                    str(payout.carried_forward_in),
                    str(payout.eligible_payout_before_tds),
                    str(payout.tds_amount),
                    str(payout.net_payout),
                    str(payout.carried_forward_out),
                    payout.status,
                    payout.created_at.isoformat(),
                ),
            )
        return payout

    def calculate_all_weekly_payouts(self) -> list[Payout]:
        """Compute weekly payouts for all weeks present in sessions/cancellations across all tutors."""
        conn = self.db.connect()
        date_rows = conn.execute(
            """
            SELECT scheduled_start AS dt FROM sessions
            UNION
            SELECT cancelled_at AS dt FROM tutor_cancellations
            """
        ).fetchall()
        if not date_rows:
            return []

        weeks: set[date] = set()
        for r in date_rows:
            d = datetime.fromisoformat(r["dt"]).date()
            weeks.add(d - timedelta(days=d.weekday()))

        tutor_rows = conn.execute("SELECT tutor_id FROM tutors ORDER BY tutor_id ASC").fetchall()
        payouts: list[Payout] = []
        for week_start in sorted(weeks):
            for tr in tutor_rows:
                payout = self.calculate_weekly_payout(tr["tutor_id"], week_start)
                if (
                    payout.completed_sessions > 0
                    or payout.penalties_amount > Decimal("0.00")
                    or payout.carried_forward_in != Decimal("0.00")
                ):
                    payouts.append(payout)
        return payouts
