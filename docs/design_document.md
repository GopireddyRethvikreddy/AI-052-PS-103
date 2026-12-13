# System Design Document — AI-052-PS-103

## 1. Architecture Overview

The engine follows a layered, modular Object-Oriented architecture with strict separation between domain models, business services, SQLite persistence, command processing, and report generation:

- **`src/models/`**: Immutable/validated domain dataclasses (`Tutor`, `Student`, `Session`, `Package`, `Coupon`, `Payout`, custom exceptions).
- **`src/database/`**: SQLite schema (`schema.sql`) and atomic transaction manager (`db.py`).
- **`src/services/`**: Pure business logic services (`TutorService`, `MatchingService`, `PricingService`, `SessionService`, `CancellationService`, `RatingService`, `ReliabilityService`, `PayoutService`).
- **`src/engine/`**: `CommandProcessor` (CSV/JSON ingestion, validation, event deduplication) and `MarketplaceEngine` (orchestration facade).
- **`src/reports/`**: Deterministic stdout and CSV exporters for match decisions, session ledger, reliability audit logs, and weekly payout statements.

## 2. Module Ownership (Team Split)

> Update the Member Name column with your team's names before final submission.

| Module | Files | Owner |
| :--- | :--- | :--- |
| **Domain Models & Persistence** | `src/models/*`, `src/database/*` | Member 1 |
| **Matching & Pricing Engine** | `src/services/matching_service.py`, `src/services/pricing_service.py`, `src/services/tutor_service.py` | Member 2 |
| **Lifecycle, Rating, Reliability & Payouts** | `src/services/session_service.py`, `cancellation_service.py`, `rating_service.py`, `reliability_service.py`, `payout_service.py` | Member 3 (or shared) |
| **CLI, Reports & Test Suite** | `src/engine/*`, `src/reports/*`, `main.py`, `tests/*` | All Members |

## 3. Core Algorithms

### 3.1 Matching Algorithm
1. **Suspension & Demotion Check**: Exclude tutors where `is_currently_suspended(start_dt)` or `is_demoted` is True.
2. **Eligibility Filter**: Match `subject`, `grade_band` (`1-5`, `6-8`, `9-10`, `11-12`), `language`, non-overlapping `weekly_availability` covering `[start_dt, end_dt]`, and no conflicting `MATCHED`/`CONFIRMED` session.
3. **Deterministic Ranking**:
   - `RatePenalty = (TutorRate - CheapestEligibleRate) / 100`
   - `Score = Rating * 10 + Reliability * 5 - RatePenalty` (rounded to 4 decimal places).
   - Sort key: `(-Score, WeeklySessionsCount, TutorID)`.

### 3.2 Pricing Algorithm
1. `BasePrice = HourlyRate * Duration / 60` (all money uses `Decimal` + `ROUND_HALF_UP`).
2. **Package Discount**: `10%` (8-pack) or `15%` (16-pack) if valid, unexpired (`<= 60` days), and same tutor.
3. **Surge**: `1.25x` only if NOT a package session, weekday `18:00–21:00`, and `< 3` eligible tutors.
4. **Coupon**: Applied last (max 1 per session), clamped so final price cannot drop below `Rs 100.00`.

### 3.3 Weekly Payout Algorithm
1. **Week Bounds**: Monday `00:00` to Sunday `23:59:59`; payout date = Wednesday.
2. **Commission Tier (at week close)**: `<10` completed = `25%`, `10–24` = `20%`, `25+` = `15%`.
3. **Minimum Payout**: If `Earnings - Commission - Penalties + CarryForwardIn < 500`, carry forward to next week without altering next week's commission tier.
4. **TDS 194J**: If `CumulativeAnnualPaid + EligibleBeforeTDS > 30,000`, deduct `10%` TDS on the full `EligibleBeforeTDS`.

## 4. Viva Preparation Q&A

1. **Why is the commission tier resolved at week close rather than per session?**
   Because the tier depends on the tutor's *total* completed sessions for the Monday–Sunday week (`<10`, `10–24`, `25+`). Resolving per session would misprice early-week sessions before the final weekly volume is known.
2. **How do tie-breaks work in the ranking formula?**
   First by highest `Score` (to 4 decimal places), then by fewest active/completed sessions in that Monday–Sunday week (to balance load fairly), then by lexicographically lowest `tutor_id` (for 100% determinism).
3. **Why use `Decimal` instead of `float`?**
   Floating-point binary representation introduces rounding drift (e.g., `0.1 + 0.2 != 0.3`). `Decimal` with `ROUND_HALF_UP` guarantees exact financial accounting down to the paisa.
4. **How does a demoted tutor regain matching eligibility?**
   By completing `5` further `DIRECT` booking sessions (since they are excluded from marketplace matching while demoted).
