# ADR-0006: Refuse or warn instead of quoting where the model is weak

- **Status:** Accepted
- **Date:** 2026-12-07 (Stage 08 decision "go with limits", built in Stage 09)

## Context
The test month showed clear weak spots:

| Trips | Within ±$2.50 | Mean error |
|---|--:|--:|
| All | 89.5% | -$0.39 |
| LaGuardia | 69.2% | -$0.99 |
| Newark | 51.6% | -$1.93 |
| Over 20 straight-line miles (557 trips) | 16.2% | -$15.57 |

A wrong quote costs more than no quote: an over-quote loses the booking, a large under-quote
creates a complaint and a dispute with the driver.

## Options
1. Quote everything and accept the errors.
2. Delay launch until the weak groups are fixed.
3. **Launch with limits:** quote where the model is good, warn where it is weaker, refuse where it fails.

## Decision
Business rules in the quote service, set in `configs/config.yaml` (`deployment.rules`):
- **Refuse** if pickup or dropoff is outside the New York training area.
- **No quote** if pickup equals dropoff (under 0.01 mile) or the trip is over 20 straight-line miles.
- **Wider range and a message** for LaGuardia and Newark trips.

Every response carries a status (`ok`, `wide_range`, `no_quote`, `refused`) and messages, so the app can show "metered fare" instead.

## Consequences
- The 99.995% of trips under 20 miles keep the good quotes; the worst 0.005% never see a bad one.
- The no-quote share is monitored monthly (warning if it doubles), so a rule that starts
  blocking too many trips is noticed.
- The rules are config, not code: they can be changed after a retrain without a code release.
