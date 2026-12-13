# Business Rules Registry (AI-052-PS-103)

| Rule ID | Category | Rule Summary |
| :--- | :--- | :--- |
| **BR-01** | Matching Filter | Tutor must teach the requested subject, cover the student's grade band (`1-5`, `6-8`, `9-10`, `11-12`), share the requested language, and have a non-overlapping weekly availability slot fully covering the requested window. Allowed durations: `30`, `45`, or `60` minutes. |
| **BR-02** | Matching Rank | Among eligible tutors: `Score = Rating * 10 + Reliability * 5 - RatePenalty`, where `RatePenalty = (TutorRate - CheapestEligibleRate) / 100`. Highest score wins; ties broken by fewer sessions this week, then lower `tutor_id`. |
| **BR-03** | Pricing & Surge | `Base = HourlyRate * Duration / 60`. Surge `1.25x` applies only if weekday (`Mon–Fri`), start time is `18:00–21:00`, `< 3` eligible tutors, and NOT a package session. |
| **BR-04** | Packages | 8-session pack gives `10%` off; 16-session pack gives `15%` off. Valid for `60` days from purchase, bound to the same tutor, applied per session. Unused sessions after expiry are forfeited; bookings after `expires_at` are rejected. |
| **BR-05** | Student Cancellation & Reschedule | Student cancel: `>24h` = 100% refund; `6–24h` = 50% refund; `<6h` = 0% refund. Reschedule is free only if `>12h` before start, same tutor, new slot within `7` days, and `<2` prior free reschedules in the chain; otherwise treated as cancellation + new booking. |
| **BR-06** | Tutor Cancellation | Tutor cancel: `>24h` = reliability `-0.1`, Rs 0 penalty; `6–24h` = reliability `-0.3`, Rs 200 penalty; `<6h` = reliability `-0.5`, Rs 500 penalty, plus a `20%` credit coupon for the student. Reliability is clamped to `[0, 5]` and recovers `+0.05` per completed session. |
| **BR-07** | No-Show | Student no-show (tutor waited `>= 10` min) charges full session fee (0% refund). Tutor no-show is treated as `<6h` tutor cancellation (`-0.5` reliability, Rs 500 penalty, 20% coupon) plus full refund to student. |
| **BR-08** | Platform Commission | Applied at week close on completed sessions: `<10` sessions = `25%`, `10–24` = `20%`, `25+` = `15%`. |
| **BR-09** | Weekly Payout & TDS | Week is Monday–Sunday, paid Wednesday. `Eligible = Earnings - Commission - Penalties + CarryForwardIn`. Minimum payout Rs `500` else carried forward (without affecting next week's commission tier). Section 194J TDS (`10%`) is deducted on the full eligible payout once cumulative annual payout exceeds Rs `30,000`. |
| **BR-10** | Rating & Demotion | Student rates `1–5` after completion. Tutor rating = average of last `20` ratings. If rating `< 3.5` after `>= 10` ratings, tutor is demoted (excluded from matching) until `5` further `DIRECT` booking sessions are completed. |
| **BR-11** | Suspension | `3` tutor cancellations `<6h` within `30` days suspends matching for `14` days. Existing confirmed sessions are honoured. |
| **BR-12** | Precedence | Matching: `Suspension/Demotion -> Eligibility Filter -> Ranking`. Pricing: `Package Discount -> Surge Exclusion -> Coupon Credit` (max 1 coupon per session, applied last, cannot reduce price below Rs `100`). |
