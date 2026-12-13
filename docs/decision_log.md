# Decision Log (AI-052-PS-103)

This log documents explicit engineering assumptions made where the problem statement allowed minor interpretation.

| ID | Topic | Decision & Rationale |
| :--- | :--- | :--- |
| **DL-01** | Surge Window Upper Bound | `18:00 <= start_time <= 21:00` on weekdays (`Mon–Fri`). A session starting at `20:30` for 30 minutes (ending `21:00`) is inside the surge window; `21:00` inclusive is treated as the boundary. |
| **DL-02** | Tutor Cancellation Student Refund | When a tutor cancels a session (`CANCEL_TUTOR`) or no-shows (`NO_SHOW_TUTOR`), the student receives a 100% refund of `final_price`. |
| **DL-03** | Student No-Show Earnings | Since `NO_SHOW_STUDENT` charges the full session fee to the student, it is included in the tutor's weekly gross earnings alongside `COMPLETED` sessions. |
| **DL-04** | Minimum Coupon Floor | If a session's pre-coupon price is `>= Rs 100` and a coupon would reduce it below `Rs 100`, the final price is clamped to `Rs 100.00`. If a pre-coupon price is already `< Rs 100`, the coupon does not reduce it further. |
| **DL-05** | TDS 194J Cumulative Basis | Cumulative annual payout tracks `eligible_payout_before_tds` for `PAID` payouts within the calendar year of `payout_date` (Wednesday). Once `cumulative_before + current_eligible > 30000.00`, `10%` TDS is deducted on the full `current_eligible` amount. |
| **DL-06** | Carried-Forward Threshold | If `eligible_payout_before_tds < 500.00`, `net_payout = 0.00`, `tds_amount = 0.00`, `status = CARRIED_FORWARD`, and the full balance carries forward into the next week's `carried_forward_in`. |
| **DL-07** | Timestamps | All CSV/JSON timestamps are parsed as naive ISO-8601 local marketplace timestamps (`YYYY-MM-DDTHH:MM:SS`) for deterministic weekday/hour comparisons without host timezone drift. |
